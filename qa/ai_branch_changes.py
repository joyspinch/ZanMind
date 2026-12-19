"""Compare AI selection, pre-edit snapshot and saved outline on an isolated Windows desktop."""
import argparse
import json
from pathlib import Path
import sys
import tempfile
import threading
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
import test_ai
from test_workflows import click, read_root
from verify_delivery import load, require, sha
from windows_desktop import desktop_name


def setup(profile):
    doc = profile / 'before.xmind'
    leaf = dict(id='existing', title='Check', notes={'plain': {'content': 'Private leaf'}},
                labels=['Retain'], href='https://example.invalid/hidden')
    root = dict(id='root', title='Root', notes={'plain': {'content': 'Private root'}},
                children={'attached': [leaf]})
    with zipfile.ZipFile(doc, 'w') as book:
        book.writestr('content.json', json.dumps([dict(id='sheet', title='Source', rootTopic=root)]))
    return doc


def children(topic):
    return topic.get('children', {}).get('attached', [])


def outline(topic):
    return [topic['title'], [outline(child) for child in children(topic)]]


def verify(folder, selected, undone):
    editor = {c['name']: c for c in load(folder / 'chosen.json')['inputTargets']}
    require(editor['AiPreview']['value'] == test_ai.BRANCH_DRAFT, 'Unexpected preview')
    for index, size in enumerate((2, 3)):
        row = editor[f'AiBranch{index}']
        require(row['text'] == f'{index+1}. (+{size}) Check'
                and row['isChecked'] == str(index == selected).lower(), 'Wrong duplicate heading or selection')
    original, = folder.rglob('snapshots/*.xmind')
    saved, = folder.rglob('before.xmind')
    before, after = read_root(original), read_root(saved)
    require(outline(before) == ['Root', [['Check', []]]], 'Snapshot was taken after insertion')
    for root in (before, after):
        leaf = children(root)[0]
        require(root['id'] == 'root' and root['notes']['plain']['content'] == 'Private root'
                and leaf['id'] == 'existing' and leaf['notes']['plain']['content'] == 'Private leaf'
                and leaf['labels'] == ['Retain'] and leaf['href'] == 'https://example.invalid/hidden',
                'Existing branch metadata changed')
    expected = outline(before)
    if not undone:
        subtree = ['Omit', []] if selected == 0 else ['Keep', [['Detail', []]]]
        expected[1].append(['Local plan', [['Check', [subtree]]]])
    require(outline(after) == expected, 'Selected branch differs from the saved tree')
    return dict(session=folder.name, selected=selected, undone=undone, snapshot=sha(original),
                archive=sha(saved), preview=sha(folder / 'chosen.json'), before=outline(before), after=outline(after))


def exercise(server, lang, save, selected, undone):
    undo, redo = {'en': ('Undo', 'Redo'), 'es': ('Deshacer', 'Rehacer'),
                  'zh-CN': ('撤销', '重做'), 'zh-TW': ('復原', '重做')}[lang]
    steps = ['wait 2600'] + click('BtnAiBranch') + ['clickid AiSend', 'wait 1600', 'redraw full']
    steps += click('AiBranchNone', f'AiBranch{selected}') + ['dump tree chosen.json']
    steps += click('AiInsert', undo)
    if not undone:
        steps += click(redo)
    steps += click(save) + ['wait 1600']
    folder = test_ai.run(server, 'branches', steps, lang=lang, setup=setup, timeout=45)
    path, request = server.requests[0]
    require(len(server.requests) == 1 and path.endswith('/chat/completions')
            and request['messages'][-1]['content'] == '- Root\n  - Check'
            and all(token not in json.dumps(request) for token in ('Private root', 'Private leaf', 'example.invalid')),
            'Unexpected AI request or exposed metadata')
    return verify(folder, selected, undone)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    args = parser.parse_args()
    require(__debug__ and desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py without optimization')
    test_ai.EXE = args.exe.resolve(strict=True)
    output = Path(tempfile.mkdtemp(prefix='branch-changes-', dir=test_ai.OUTPUT))
    print(output, flush=True)
    report = dict(sha256=sha(test_ai.EXE), cases={}, scope='loopback mock only')
    with test_ai.ThreadingHTTPServer(('127.0.0.1', 0), test_ai.MockModel) as server:
        threading.Thread(target=server.serve_forever, daemon=True).start()
        try:
            for lang, save, selected, undone in [('en', 'Save', 0, False), ('es', 'Guardar', 1, False),
                                                  ('zh-CN', '保存', 0, True), ('zh-TW', '儲存', 1, True)]:
                report['cases'][lang] = exercise(server, lang, save, selected, undone)
                print('PASS', lang, flush=True)
        finally:
            server.shutdown()
    require(sha(test_ai.EXE) == report['sha256'], 'Program changed')
    (output / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')

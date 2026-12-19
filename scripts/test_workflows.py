"""Windows desktop tests for paged lists and saved XMind data in isolated profiles."""
import ctypes
from itertools import combinations
import json
import threading
from uuid import uuid4
import zipfile

from test_ai import LONG_REPLY, OUTPUT, MockModel, ThreadingHTTPServer, run
from test_layout import contained, narrow


def sample():
    path = OUTPUT / f'tasks-{uuid4().hex}.xmind'
    topics = [{'id': f't{i}', 'title': f'Item {i:02d} ' + '长任务主题名称文字显示是否存在问题' * 4,
               'labels': [f'Tag-{i:02d} ' + 'Roadmap' * 12], 'markers': [{'markerId': 'task-0'}]}
              for i in range(1, 18)]
    root = {'id': 'root', 'title': 'Root', 'children': {'attached': topics}}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('content.json', json.dumps([{'id': 'sheet', 'title': 'Operations', 'rootTopic': root}], ensure_ascii=False))
    return path, topics


def read_root(path):
    with zipfile.ZipFile(path) as archive:
        assert archive.testzip() is None
        return json.loads(archive.read('content.json'))[0]['rootTopic']


def click(*buttons):
    return [cmd for name in buttons for cmd in ['clickid ' + name, 'wait 350', 'redraw full']]


def capture(stage):
    return ['dump tree ' + stage + '.json', 'dump pixels ' + stage + '.zpx']


def targets(folder, stage, prefix, *required):
    tree = json.loads((folder / (stage + '.json')).read_text(encoding='utf-8'))
    buttons = {c['name']: c for c in tree['inputTargets'] if c['name'].startswith(prefix)}
    assert set(required) <= buttons.keys(), (stage, required, list(buttons))
    for c in buttons.values():
        contained(tree['root'], c)
    for a, b in combinations(buttons.values(), 2):
        assert any(a[axis] + a[size] <= b[axis] or b[axis] + b[size] <= a[axis]
                   for axis, size in [('x', 'w'), ('y', 'h')]), (stage, a, b)
    return buttons


def protected_history(server, doc):
    # Keep the old archive open without FILE_SHARE_DELETE throughout the
    # Windows run. A failed removal must not orphan a recoverable snapshot.
    record = {'id': 'locked', 'label': '项目🚀' * 170, 'timestamp': 'Very long date ' * 48,
              'topicCount': 2147483647, 'documentName': 'Document' * 40}
    opened = []

    def setup(profile):
        history = profile / 'snapshots'
        history.mkdir()
        archive = history / 'locked.xmind'
        archive.write_bytes(doc.read_bytes())
        opened.append(archive.open('rb'))
        (history / 'index.json').write_text(json.dumps([record]), encoding='utf-8')
        return doc

    try:
        steps = (['wait 2600'] + click('BtnSnapshots') + capture('before') + click('SnapshotDelete0')
                 + ['wait 2500', 'redraw full'] + capture('after'))
        folder = run(server, 'protected-history', steps, lang='es', setup=setup, client=narrow, timeout=35)
        assert not server.requests
        for stage in ('before', 'after'):
            rows = targets(folder, stage, 'Snapshot', 'SnapshotDelete0', 'SnapshotRestore0', 'SnapshotNote')
            end = rows['SnapshotTake']['x'] + rows['SnapshotTake']['w']
            for name in ('SnapshotDelete0', 'SnapshotRestore0'):
                btn = rows[name]
                assert btn['x'] + btn['w'] <= end and btn['w'] >= btn['prefW'], (stage, name, btn)
        history = folder / 'ZanMind/snapshots'
        assert json.loads((history / 'index.json').read_text(encoding='utf-8')) == [record]
        assert (history / 'locked.xmind').read_bytes() == doc.read_bytes()
    finally:
        for file in opened:
            file.close()
    print('PASS: locked snapshot remains visible with long title and timestamp', flush=True)


def tests(server):
    doc, originals = sample()
    def desktop(name, steps, lang='zh-CN'):
        folder = run(server, name, ['wait 2600'] + steps, lang=lang, document=doc, client=narrow, timeout=70)
        assert not server.requests
        return folder

    folder = desktop('tasks', click('BtnBoard', 'Board1Next') + capture('board') +
                     click('Board1Item4Right') + capture('moved') + click('BoardClose', 'BtnFilter', 'FilterNext') +
                     capture('filter') + click('FilterToggle6', 'FilterClear', '保存') + ['wait 1600'])
    targets(folder, 'board', 'Board', 'Board1Prev', 'Board1Item7Locate', 'BoardClose')
    targets(folder, 'moved', 'Board', 'Board1Item4Right', 'Board2Item0Left', 'BoardClose')
    rows = targets(folder, 'filter', 'Filter', 'FilterPrev', 'FilterLabel', 'FilterApply')
    for i in range(6, 12):
        toggle, title = rows[f'FilterToggle{i}'], rows[f'FilterJump{i}']
        assert toggle['w'] >= toggle['h'] and title['w'] > toggle['w'] * 5
    saved = read_root(doc)['children']['attached']
    assert len(saved) == len(originals)
    for i, (before, after) in enumerate(zip(originals, saved), 1):
        assert all(before[key] == after[key] for key in ('id', 'title', 'labels'))
        expected = {5: 'task-50', 6: 'task-done'}.get(i, 'task-0')
        assert after['markers'] == [{'markerId': expected}], (i, after['markers'])

    folder = desktop('reopen', click('BtnBoard') + capture('reopened') + click('BoardClose', 'BtnFilter', 'FilterLabel') +
                     ['type Tag-17', 'wait 350', 'keydown 13 0', 'wait 400', 'redraw full'] + capture('label'), 'en')
    targets(folder, 'reopened', 'Board', 'Board1Next', 'Board2Item0Left', 'Board3Item0Left')
    rows = targets(folder, 'label', 'Filter', 'FilterJump0', 'FilterToggle0')
    assert 'FilterJump1' not in rows and 'FilterNext' not in rows

    folder = desktop('links', click('BtnCmd', 'PaletteNext', 'PaletteNext') + capture('commands') +
                     click('PaletteItem19', 'LinkNext') + capture('links') + click('LinkItem15', '保存') + ['wait 1600'])
    targets(folder, 'commands', 'Palette', 'PaletteItem18', 'PaletteItem26', 'PalettePrev')
    targets(folder, 'links', 'Link', 'LinkItem8', 'LinkItem15', 'LinkNext', 'LinkPrev')
    assert read_root(doc)['href'] == 'xmind:#t16'

    protected_history(server, doc)
    note = 'This snapshot has a long name ' * 4
    folder = desktop('history', click('BtnSnapshots', 'SnapshotNote') + ['type ' + note.strip()] +
                     click(*(['SnapshotTake'] * 9)) + capture('history') + click('SnapshotNext') + capture('oldest') +
                     click('SnapshotDelete8') + capture('remaining') + click('SnapshotRestore7', 'BtnBoard') + capture('restored'))
    targets(folder, 'history', 'Snapshot', 'SnapshotNext', 'SnapshotRestore7', 'SnapshotDelete7')
    targets(folder, 'oldest', 'Snapshot', 'SnapshotPrev', 'SnapshotRestore8', 'SnapshotDelete8')
    remaining = targets(folder, 'remaining', 'Snapshot', 'SnapshotRestore0', 'SnapshotRestore7')
    assert 'SnapshotNext' not in remaining and 'SnapshotPrev' not in remaining
    assert len(list(folder.rglob('snapshots/*.xmind'))) == 8
    targets(folder, 'restored', 'Board', 'Board2Item0Left', 'Board3Item0Left')

    folder = run(server, 'long-reply', ['wait 2600'] + click('BtnAiBranch', 'AiSend') +
                 ['wait 1400', 'redraw full'] + capture('preview') + click('AiInsert', 'AiAppendNote', '保存') +
                 ['wait 1600'], lang='zh-CN', document=doc, client=narrow, timeout=70)
    assert len(server.requests) == 1
    targets(folder, 'preview', 'Ai', 'AiPreview', 'AiInsert', 'AiNewSheet', 'AiDiscard', 'AiAppendNote')
    root = read_root(doc)
    assert root['notes']['plain']['content'] == LONG_REPLY
    assert len(root['children']['attached']) == 17 and root['href'] == 'xmind:#t16'
    print('PASS: paging, task save/reopen, label search, command palette, internal links, snapshots and AI notes')


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), MockModel) as httpd:
        threading.Thread(target=httpd.serve_forever, daemon=True).start()
        try:
            tests(httpd)
        finally:
            httpd.shutdown()

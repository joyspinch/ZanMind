"""Long document names, speaker notes and modal actions at the minimum window size."""
import ctypes
import json
from uuid import uuid4
import zipfile

from test_ai import MockModel, OUTPUT, ThreadingHTTPServer, run
from test_layout import narrow
from test_workflows import capture, click, read_root, targets


NOTE = 'First line of notes.\nSecond line\n' + '备注正文' * 400


def fixture():
    path = OUTPUT / ('项目计划-' + '产品迭代' * 13 + f'-2026-{uuid4().hex[:6]}.xmind')
    title = '年度产品路线图 · 交付计划🚀' + 'LongTitle' * 18
    children = [{'id': f'node{i}', 'title': f'{i+1}·{title}'} for i in range(13)]
    root = {'id': 'root', 'title': title, 'markers': [{'markerId': 'priority-1'}],
            'notes': {'plain': {'content': NOTE}}, 'children': {'attached': children}}
    with zipfile.ZipFile(path, 'w') as archive:
        archive.writestr('content.json', json.dumps([{'id': 'sheet', 'title': title, 'rootTopic': root}], ensure_ascii=False))
    return path


def key(code):
    return [f'keydown {code} 0', f'keyup {code} 0', 'wait 350', 'redraw full']


def check(server, lang, recent, new):
    doc = fixture()
    steps = (['wait 2600'] + click(recent) + capture('recent') + click('RecentOpen0') + ['wait 2600'] +
             click('BtnPresentation') + capture('slide') + key(39) + capture('right') + key(37) + capture('left') +
             click('SlideNotes') + capture('notes') + click('SlideNext') + capture('next') +
             click('SlidePrev', 'SlideClose', 'BtnBoard', 'Board0Item0Right', 'BoardClose', new) + capture('prompt') +
             click('DocumentCancel', new, 'DocumentSave') + ['wait 3000', 'redraw full'] + capture('blank'))
    out = run(server, 'dialogs-' + lang, steps, document=doc, lang=lang, client=narrow, timeout=60)
    assert not server.requests
    buttons = targets(out, 'recent', 'Recent', 'RecentOpen0', 'RecentClose', 'RecentClear')
    assert buttons['RecentOpen0']['w'] >= 2 * buttons['RecentOpen0']['h']
    for stage in ('slide', 'left', 'notes'):
        buttons = targets(out, stage, 'Slide', 'SlideNotes', 'SlideSync', 'SlideNext', 'SlideClose')
        assert 'SlidePrev' not in buttons
        footer = buttons['SlideClose']
        assert abs(buttons['SlideSync']['y'] - footer['y']) < footer['h'] // 2
        assert ('SlideFullNote' in buttons) == (stage == 'notes')
        if stage == 'notes':
            note = buttons['SlideFullNote']
            assert note['y'] + note['h'] < footer['y']
    for stage in ('right', 'next'):
        buttons = targets(out, stage, 'Slide', 'SlidePrev', 'SlideNext', 'SlideClose')
        assert 'SlideNotes' not in buttons and 'SlideFullNote' not in buttons
    targets(out, 'prompt', 'Document', 'DocumentSave', 'DocumentDiscard', 'DocumentCancel')
    targets(out, 'blank', 'Btn', 'BtnBoard')
    root = read_root(doc)
    assert root['notes']['plain']['content'] == NOTE
    assert root['children']['attached'][0]['markers'] == [{'markerId': 'task-0'}]
    print('PASS: saved long filename, speaker notes, navigation and modal buttons', lang, flush=True)


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    OUTPUT.mkdir(parents=True, exist_ok=True)
    with ThreadingHTTPServer(('127.0.0.1', 0), MockModel) as httpd:
        for language, recent_label, new_label in [('zh-CN', '最近', '新建'), ('es', 'Recientes', 'Nuevo'),
                                                  ('zh-TW', '最近', '新增'), ('en', 'Recent', 'New')]:
            check(httpd, language, recent_label, new_label)

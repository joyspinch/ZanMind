"""Windows layout regression at the current monitor DPI, using only the launched app."""
import ctypes
from ctypes import wintypes
import json
import struct
import time
from uuid import uuid4
import zipfile

from test_ai import run, OUTPUT, MockModel, ThreadingHTTPServer


LONG_TITLE = '长标题 🚀 ' + 'Supercalifragilistic' * 9
ACTION_LABELS = {
    # category, local-only indicator, rename, range, close, version
    'es': ('Vista', 'Solo local', 'Renombrar', 'Usar selección', 'Cerrar', 'Versión'),
    'zh-CN': ('视图', '仅限本机', '重命名', '应用选区', '关闭', '版本'),
    'zh-TW': ('檢視', '僅限本機', '重新命名', '套用選取範圍', '關閉', '版本'),
    'en': ('View', 'Local only', 'Rename', 'Use selection', 'Close', 'Version'),
}


def narrow(proc, folder, deadline):
    user = ctypes.WinDLL('user32', use_last_error=True)
    windows = []
    started = time.monotonic()
    record = dict(pid=proc.pid, polls=0, empty_polls=0, resized=False)
    results = folder / 'results.log'

    @ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)
    def find(hwnd, _):
        owner = wintypes.DWORD()
        user.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if proc.pid == owner.value and user.IsWindowVisible(hwnd):
            windows.append(hwnd)
        return True

    try:
        # Startup can outlast the script's initial wait. The wait starts only
        # when the driver runs. Never resize after the first scripted redraw.
        while time.monotonic() < deadline:
            if proc.poll() is not None:
                raise AssertionError(f'Application exited before resize: {proc.returncode}')
            record['polls'] += 1
            # A fresh private desktop can have zero windows. Clear the
            # previous API's error before interpreting a zero return.
            ctypes.set_last_error(0)
            if not user.EnumWindows(find, 0):
                error = ctypes.get_last_error()
                if error:
                    raise ctypes.WinError(error)
                record['empty_polls'] += 1
            if windows:
                hwnd = windows[0]
                dpi = user.GetDpiForWindow(hwnd)
                if dpi <= 0:
                    raise AssertionError('Invalid window DPI')
                width, height = 960*dpi//96, 600*dpi//96
                if not user.SetWindowPos(hwnd, 0, 0, 0, width, height, 0x16):
                    raise ctypes.WinError(ctypes.get_last_error())
                bounds = wintypes.RECT()
                if not user.GetWindowRect(hwnd, ctypes.byref(bounds)):
                    raise ctypes.WinError(ctypes.get_last_error())
                actual = [bounds.right - bounds.left, bounds.bottom - bounds.top]
                record.update(hwnd=hwnd, dpi=dpi, requested=[width, height], actual=actual)
                if actual != [width, height]:
                    raise AssertionError(f'Incorrect window size: {actual}')
            if results.exists() and 'redraw full' in results.read_text(encoding='utf-8').splitlines():
                raise AssertionError('Missed initial resize before first redraw')
            if windows:
                record['resized'] = True
                return
            time.sleep(.02)
        raise AssertionError('No visible application window within scenario deadline')
    finally:
        record['elapsed'] = time.monotonic() - started
        (folder / 'window.json').write_text(json.dumps(record, indent=2), encoding='utf-8')


def fixture():
    path = OUTPUT / f'long-{uuid4().hex}.xmind'
    children = [{'id': f'sub{i}', 'title': f'Target {i}\n{LONG_TITLE}'} for i in range(4)]
    links = [{'id': f'rel{i}', 'end1Id': 'root', 'end2Id': child['id'], 'title': f'Link {i} {LONG_TITLE}'}
             for i, child in enumerate(children)]
    root = {'id': 'root', 'title': LONG_TITLE, 'labels': ['企业标签' * 12, '第二个标签', '优先级'],
            'children': {'attached': children},
            'boundaries': [{'id': 'b1', 'range': '(0,1)', 'title': 'Boundary ' + LONG_TITLE}],
            'summaries': [{'id': 's1', 'range': '(2,3)', 'title': 'Summary ' + LONG_TITLE}]}
    sheet = {'id': 'sheet1', 'title': LONG_TITLE, 'rootTopic': root, 'relationships': links}
    with zipfile.ZipFile(path, 'w') as z:
        z.writestr('content.json', json.dumps([sheet], ensure_ascii=False))
    return path


def controls(node):
    yield node
    for child in node.get('kids', []):
        yield from controls(child)


def contained(parent, child):
    for axis, length in [('x', 'w'), ('y', 'h')]:
        assert child[length] > 0 and parent[axis] <= child[axis] and (child[axis] + child[length] <=
            parent[axis] + parent[length]), (parent['name'], child['name'], axis, child[axis], child[length])


def action_steps():
    # Imported here because test_workflows also uses narrow() and contained().
    from test_workflows import click, capture
    steps = (click('BtnCmd') + capture('palette') + click('PaletteNext') + capture('more') +
             click('PaletteQuery') + ['type Ctrl+Shift+Space', 'wait 350', 'redraw full', 'dump tree match.json'] +
             click('PaletteClose') + ['keydown 112 0', 'keyup 112 0', 'wait 350', 'redraw full'] + capture('keys0'))
    for page in range(1, 4):
        steps += click('ShortcutsNext') + ['move 4 4', 'redraw full'] + capture(f'keys{page}')
    steps += (click('ShortcutsPrev', 'ShortcutsClose', 'BtnRelationships') + capture('annotations') +
              click('AnnotationItem0Title') + ['type Draft', 'wait 350', 'dump tree draft.json'] +
              click('AnnotationNext') + capture('summary') + click('AnnotationPrev') + ['dump tree back.json'] +
              click('AnnotationClose', 'BtnCmd', 'PaletteItem7') + capture('demo') +
              click('DemoADraft') + ['type LocalChange'] + click('DemoARename', 'DemoCRefresh') +
              ['dump tree refreshed.json'] + click('DemoClose', 'BtnCmd', 'PaletteItem7') +
              ['dump tree reopened.json'] + click('DemoClose'))
    return steps


def check_shortcut_rows(path, nav, close, left):
    # Passive labels are absent from the modal input tree. Count separated text
    # bands in both columns between the actual pager and footer, at the host DPI.
    image = path.read_bytes()
    magic, x, y, width, height, bpp = struct.unpack_from('<4s5i', image)
    assert magic == b'ZPX1' and bpp == 4 and x == 0 and len(image) == 24 + width * height * bpp
    top, bottom = nav['y'] + nav['h'] - y, close['y'] - y
    assert 0 <= top < bottom <= height
    scale = nav['h'] / 24
    assert bottom - top >= 9 * nav['h'], (path, top, bottom)
    for start, end in [(left, left + round(180 * scale)), (left + round(188 * scale), width - left)]:
        assert 0 <= start < end <= width
        bands, last = 0, -height
        for line in range(top, bottom):
            offset = 24 + (line * width + start) * bpp
            green = image[offset + 1:offset + (end - start) * bpp:bpp]
            if max(green) - min(green) > 45:
                if line - last > round(4 * scale):
                    bands += 1
                last = line
        assert bands >= 9, (path, start, end, bands)


def check_actions(folder, lang):
    from test_workflows import targets
    category, local, rename, use_range, close, version = ACTION_LABELS[lang]

    def buttons(stage, prefix, *required):
        items = targets(folder, stage, prefix, prefix + 'Close', *required)
        assert items[prefix + 'Close']['text'] == close, (stage, lang, items)
        for name, item in items.items():
            assert item['pointerHit'] and item['enabled'], (stage, name)
            if item['kind'] == 'Button':
                assert item['w'] >= item['prefW'], (stage, name, item['w'], item['prefW'])
        return items

    for stage, first in [('palette', 0), ('more', 9)]:
        rows = buttons(stage, 'Palette', 'PaletteNext', 'PaletteQuery')
        assert ('PalettePrev' in rows) == (first != 0)
        names = [f'PaletteItem{i}' for i in range(first, first + 9)]
        assert {k for k in rows if k.startswith('PaletteItem')} == set(names)
        for name in names:
            assert rows[name]['w'] == rows['PaletteQuery']['w'] and '\n' not in rows[name]['text']
        if first == 0:
            assert rows['PaletteItem0']['text'].startswith(f'[{category}] ')
            assert rows['PaletteItem0']['text'].endswith('(F11)')
            assert local in rows['PaletteItem7']['text']
    match = buttons('match', 'Palette', 'PaletteItem0')
    assert set(match) == {'PaletteQuery', 'PaletteItem0', 'PaletteClose'}
    assert match['PaletteItem0']['text'].endswith('(Ctrl+Shift+Space)')

    keys = [buttons(f'keys{i}', 'Shortcuts') for i in range(4)]
    for i, items in enumerate(keys):
        assert ('ShortcutsPrev' in items) == (i > 0) and ('ShortcutsNext' in items) == (i < 3)
        nav = items['ShortcutsNext' if i == 0 else 'ShortcutsPrev']
        check_shortcut_rows(folder / f'keys{i}.zpx', nav, items['ShortcutsClose'], keys[1]['ShortcutsPrev']['x'])

    for stage, indices in [('annotations', range(5)), ('summary', range(5, 6))]:
        rows = buttons(stage, 'Annotation', 'AnnotationNext' if stage == 'annotations' else 'AnnotationPrev')
        assert ('AnnotationPrev' in rows) == (stage == 'summary')
        assert ('AnnotationNext' in rows) == (stage == 'annotations')
        assert {k for k in rows if k.endswith('Title')} == {f'AnnotationItem{i}Title' for i in indices}
        for i in indices:
            key = f'AnnotationItem{i}'
            title = rows[key + 'Title']
            assert title['text'].endswith(LONG_TITLE) and title['w'] > 5 * title['h']
            assert rows[key + 'Rename']['text'] == rename
            assert rows[key + 'Delete']['x'] > rows[key + 'Rename']['x'] > title['x']
            assert (key + 'Range' in rows) == (i >= 4)
            if i >= 4:
                assert rows[key + 'Range']['text'] == use_range
    draft = buttons('draft', 'Annotation')['AnnotationItem0Title']['text']
    assert 'Draft' in draft and buttons('back', 'Annotation')['AnnotationItem0Title']['text'] == draft

    demo = buttons('demo', 'Demo', 'DemoADraft', 'DemoBDraft', 'DemoCRefresh')
    assert 'DemoCDraft' not in demo and 'DemoCRename' not in demo
    for client in 'ABC':
        state = demo[f'Demo{client}State']
        assert state['text'] == f'{version} 0\n{LONG_TITLE}'
        assert state['w'] == demo[f'Demo{client}Refresh']['w'] and state['h'] >= demo['DemoADraft']['h'] * 4
    assert demo['DemoARename']['text'] == demo['DemoBRename']['text'] == rename
    refreshed = buttons('refreshed', 'Demo')
    assert refreshed['DemoCState']['text'] == f'{version} 1\nLocalChange'
    assert refreshed['DemoBState']['text'] == demo['DemoBState']['text']
    assert buttons('reopened', 'Demo')['DemoAState']['text'] == demo['DemoAState']['text']


def check(folder):
    for stage, target in [('main', 'BtnZoomFit'), ('studio', 'AiSend'), ('settings', 'AiSaveSettings')]:
        tree = json.loads((folder / (stage + '.json')).read_text(encoding='utf-8'))
        root = tree['root']
        assert any(c['name'] == target for c in tree['inputTargets'])
        for control in tree['inputTargets']:
            if control['name'].startswith(('Btn', 'Ai')):
                contained(root, control)
        if stage == 'main':
            bar = next(n for n in controls(root) if n['name'] == 'SheetBar')
            end = bar['x']
            for child in bar['kids']:
                contained(bar, child)
                assert child['x'] >= end, child['name']
                end = child['x'] + child['w']
            tabs = bar['kids'][0]
            assert tabs['name'] == 'SheetTabs' and tabs['w'] >= root['w'] * .14
            nav = tabs['kids'][0]
            for button in nav['kids']:
                contained(nav, button)
            assert '长标题' in json.dumps(tabs, ensure_ascii=False)
            print('client width', root['w'], 'sheet tabs', tabs['w'], flush=True)


if __name__ == '__main__':
    ctypes.windll.user32.SetProcessDPIAware()
    dpi = ctypes.windll.user32.GetDpiForSystem()
    OUTPUT.mkdir(exist_ok=True, parents=True)
    # Wait for the file-open notification to leave the driver's input layer.
    steps = ['wait 2600', 'redraw full', 'dump tree main.json', 'dump pixels main.zpx'] + action_steps() + [
             f'click {555*dpi//96} {300*dpi//96}', 'wait 250', 'redraw full', 'dump pixels child.zpx',
             'clickid BtnAiBranch', 'wait 350', 'redraw full', 'dump tree studio.json', 'dump pixels studio.zpx',
             'clickid AiSettings', 'wait 350', 'redraw full', 'dump tree settings.json', 'dump pixels settings.zpx']
    with ThreadingHTTPServer(('127.0.0.1', 0), MockModel) as server:
        document = fixture()
        for lang in ACTION_LABELS:
            result = run(server, 'layout-' + lang, steps, client=narrow, document=document, lang=lang,
                         model='a-long-model-' * 13, timeout=65)
            check_actions(result, lang)
            check(result)
    print('PASS: narrow desktop layout in four languages')

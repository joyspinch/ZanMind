"""Compare six 150% Windows demo canvases on the same machine. Requires Pillow."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import struct
import sys
import tempfile
from types import SimpleNamespace

from PIL import Image, ImageChops


ROOT = Path(__file__).resolve().parents[1]
OUTPUT = ROOT / 'build/test_artifacts'
LAYOUTS = ('balanced', 'right', 'left', 'org', 'timeline', 'fishbone')


def click(i):
    # Inspector buttons at 144 DPI in the default 2040 x 1260 window.
    return f'click {1730 + 190*(i % 2)} {234 + 54*(i // 2)}'


def capture():
    sys.path.insert(0, str(ROOT / 'qa'))
    sys.path.insert(0, str(ROOT / 'scripts'))
    import windows_desktop
    import test_ai
    if os.name != 'nt' or not windows_desktop.desktop_name().startswith('ZanMindQA'):
        raise RuntimeError('Use qa/windows_desktop.py to start the app on a private desktop')
    before = sha256(test_ai.EXE.read_bytes()).hexdigest()
    steps = ['wait 850']
    for i in range(len(LAYOUTS)):
        steps.extend([click(i), 'wait 350', 'clickid BtnZoomFit', 'wait 400', 'move 4 4',
                      'redraw full', f'dump pixels map{i}.zpx', f'dump tree map{i}.json'])
    folder = test_ai.run(SimpleNamespace(server_port=1), 'routes', steps, lang='zh-CN', timeout=70)
    if sha256(test_ai.EXE.read_bytes()).hexdigest() != before:
        raise RuntimeError('Application changed during capture')
    (folder / 'exe.sha256').write_text(before + '\n', encoding='ascii')
    return folder


def check_session(folder):
    status = json.loads((folder / 'exit.json').read_bytes())
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    if (status['exit'] != 0 or status['killed'] or status['backend'] != 'default'
            or any(t in errors for t in ('guard (', 'fatal (', 'Unhandled exception'))
            or events[-2:] != ['quit', 'DONE pass=0 fail=0 command_errors=0']):
        raise ValueError(f'Incomplete desktop run in {folder}')
    sequence = [s for s in events if s.startswith(('click', 'dump', 'redraw'))]
    expected = ['redraw full']
    for i in range(len(LAYOUTS)):
        expected.extend([click(i), 'clickid @BtnZoomFit (retained)', 'redraw full',
                         f'dump pixels -> map{i}.zpx (2040x1212 at 0,48)', f'dump tree -> map{i}.json'])
    if sequence != expected:
        raise ValueError(f'Unexpected layout sequence or DPI in {folder}')


def widgets(node):
    yield node
    for child in node.get('kids', []):
        yield from widgets(child)


def canvas(folder, i, geometry_expected=(0, 48, 2040, 1212)):
    root = json.loads((folder / f'map{i}.json').read_bytes())['root']
    nodes = [n for n in widgets(root) if n['kind'] == 'MindCanvas' and n['visible']]
    if len(nodes) != 1:
        raise ValueError(f'Expected one visible canvas at layout {i}')
    node = nodes[0]
    data = (folder / f'map{i}.zpx').read_bytes()
    magic, x, y, w, h, depth = struct.unpack_from('<4s5i', data)
    geometry = tuple(root[k] for k in ('x', 'y', 'w', 'h'))
    if (magic != b'ZPX1' or depth != 4 or len(data) != 24 + w*h*4
            or (x, y, w, h) != geometry or geometry != geometry_expected):
        raise ValueError(f'Invalid pixel buffer or window geometry at layout {i}')
    left, top = node['x'] - x, node['y'] - y
    right, bottom = left + node['w'], top + node['h']
    if not (0 <= left < right <= w and 0 <= top < bottom <= h):
        raise ValueError(f'Canvas outside pixel buffer at layout {i}')
    image = Image.frombytes('RGBA', (w, h), data[24:], 'raw', 'BGRA').convert('RGB')
    return image.crop((left, top, right, bottom))


def measure(reference, current, dest=None):
    if reference.samefile(current):
        raise ValueError('Need two independent sessions')
    check_session(reference)
    check_session(current)
    results = []
    for i, name in enumerate(LAYOUTS):
        old, new = canvas(reference, i), canvas(current, i)
        if old.size != new.size:
            raise ValueError(f'Canvas dimensions changed in {name}')
        diff = ImageChops.difference(old, new)
        bbox = diff.getbbox()
        if dest is not None:
            if bbox:
                diff.save(dest / f'{name}-diff.png')
            new.save(dest / f'{name}.png')
        results.append(dict(layout=name, size=list(new.size), before=sha256(old.tobytes()).hexdigest(),
                            after=sha256(new.tobytes()).hexdigest(), difference=list(bbox) if bbox else None))
    passed = len({r['before'] for r in results}) == len(LAYOUTS) and all(not r['difference'] for r in results)
    return dict(reference=str(reference), current=str(current), layouts=results, passed=passed)


def compare(reference, current):
    dest = Path(tempfile.mkdtemp(prefix='route-comparison-', dir=OUTPUT))
    print(dest, flush=True)
    report = measure(reference, current, dest)
    (dest / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')
    return 0 if report['passed'] else 1


def verify(folder, executable_hash):
    report_file = folder / 'report.json'
    report = json.loads(report_file.read_bytes())
    reference, current = (Path(report[k]).resolve(strict=True) for k in ('reference', 'current'))
    if any(p.parent != folder.resolve().parent or not p.name.startswith('ai-routes-')
           for p in (reference, current)):
        raise ValueError('Expected local route captures next to the comparison folder')
    if (current / 'exe.sha256').read_text(encoding='ascii').strip() != executable_hash:
        raise ValueError('Different application in canvas capture')
    measured = measure(reference, current)
    if not measured['passed'] or measured != report:
        raise ValueError('Raw pixels differ from the reference or the recorded comparison')
    for row in report['layouts']:
        with Image.open(folder / (row['layout'] + '.png')) as image:
            if (image.mode != 'RGB' or list(image.size) != row['size']
                    or sha256(image.tobytes()).hexdigest() != row['after']):
                raise ValueError('Rendered canvas differs from raw pixels')
    return dict(layouts=len(LAYOUTS), report_sha256=sha256(report_file.read_bytes()).hexdigest())


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('reference', type=Path)
    parser.add_argument('--current', type=Path, help='Compare existing evidence without starting the app')
    options = parser.parse_args()
    sys.exit(compare(options.reference.resolve(strict=True),
                     options.current.resolve(strict=True) if options.current else capture()))

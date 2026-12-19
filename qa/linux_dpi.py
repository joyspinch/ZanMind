"""Measure ZanMind X11 startup DPI, geometry and zoom on private offline Xvfb servers."""
import argparse
import itertools
import json
import os
from pathlib import Path
import re
import resource
import struct
import subprocess
import sys
import tempfile
import time
import zlib

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import linux_smoke as smoke

BASELINE = smoke.BASE / 'dynamic-dh2vtegl/ZanMind'
BASELINE_SHA = 'a24a7d28fe78378234c1c5ca0d0a3086b2df237be2b7a2655d6c8a0a0563e16e'
SDK_VERSION = '0.2.22'
CASES = {'dpi96': (96, 0), 'dpi144': (144, 0), 'dpi192': (192, 0), 'xft144': (96, 144)}
SCREEN = (3200, 2000)
CORE = {'MainToolbar': ('New', 'Open', 'Save', 'Undo', 'Redo', 'Subtopic', 'Topic', 'Export', 'Settings'),
        'SheetBar': ('BtnZoomOut', 'BtnZoomReset', 'BtnZoomIn', 'BtnZoomFit')}


def save(name, data):
    Path(name).write_text(json.dumps(data, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def verify_source(exe):
    if not exe.is_file() or not os.access(exe, os.X_OK):
        raise ValueError(f'Expected an executable file: {exe}')
    with exe.open('rb') as stream:
        header = stream.read(20)
    if not header.startswith(b'\x7fELF\x02\x01') or header[18:20] != b'\x3e\x00':
        raise ValueError(f'Expected a Linux x86-64 ELF: {exe}')
    path = exe.with_name('build.json')
    manifest = json.loads(path.read_bytes())
    sdk = manifest.get('sdk') if isinstance(manifest, dict) else None
    if not isinstance(sdk, dict) or sdk.get('version') != SDK_VERSION:
        raise ValueError(f'{path}: expected sdk.version {SDK_VERSION}')
    digest = smoke.digest(exe)
    if manifest.get('sha256') != digest:
        raise ValueError(f'{path}: sha256 does not match {exe}')
    if exe == BASELINE and digest != BASELINE_SHA:
        raise ValueError('Pinned baseline ELF changed')
    return {'exe': str(exe), 'sha256': digest, 'sdk': sdk['version'], 'build_json': str(path)}


def inside(rect, parent):
    x, y, w, h = rect
    a, b, width, height = parent
    return w > 0 and h > 0 and a <= x and b <= y and x+w <= a+width and y+h <= b+height


def overlap(r, s):
    return all(r[i] < s[i]+s[i+2] and s[i] < r[i]+r[i+2] for i in (0, 1))


def measure(path, client):
    root = json.loads(path.read_bytes())['root']
    nodes = list(smoke.walk(root))
    errors = []
    rects = {}

    def record(name, node, parent):
        rect = [node[k] for k in ('x', 'y', 'w', 'h')]
        rects[name] = rect
        if not node['visible'] or not inside(rect, parent):
            errors.append(f'{name} hidden, empty or out of bounds')
        return rect

    def pairs(names):
        for a, b in itertools.combinations(names, 2):
            if overlap(rects[a], rects[b]):
                errors.append(f'{a} overlaps {b}')

    form = record('form', root, client)
    regions = ['MainToolbar', 'OutlineHost', 'CenterPane', 'InspectorHost', 'SheetBar', 'MainStatusBar']
    collapsed = {}
    for name in regions:
        matches = [n for n in nodes if n['name'] == name]
        if name in ('OutlineHost', 'InspectorHost') and len(matches) <= 1:
            if not matches:
                collapsed[name] = 'absent'
                continue
            if not matches[0]['visible'] or matches[0]['w'] == 0:
                collapsed[name] = 'hidden' if not matches[0]['visible'] else 'zero-width'
                continue
        node, = matches
        box = record(name, node, form)
        if name == 'CenterPane':
            canvas, = [n for n in smoke.walk(node) if n['kind'] == 'MindCanvas' and n['name'] == 'mindcanvas']
            record('mindcanvas', canvas, box)
        if name in CORE:
            buttons = [n for n in node['kids'] if n['kind'] == 'Button' and n['name'] and n['visible']]
            names = [n['name'] for n in buttons]
            for key in CORE[name]:
                if names.count(key) != 1:
                    errors.append(f'{key} missing or duplicated')
            for button in buttons:
                record(button['name'], button, box)
            pairs(names)
    pairs([name for name in regions if name not in collapsed])
    # A folded column must yield its space to the center and canvas.
    for name in collapsed:
        for key in ('CenterPane', 'mindcanvas'):
            x, _, width, _ = rects[key]
            gap = x-form[0] if name == 'OutlineHost' else form[0]+form[2]-x-width
            if gap > 1:
                errors.append(f'{name} collapsed but {key} leaves a {gap}px gap')
    zoom = smoke.inspect_tree(path)['zoom']
    return {'rects': rects, 'collapsed_sidebars': collapsed, 'zoom': zoom, 'errors': errors}


def display(dpi, xft):
    info = smoke.check_server()
    text = Path('display.txt').read_text()
    dim = re.search(r'dimensions:\s+(\d+)x(\d+) pixels \((\d+)x(\d+) millimeters\)', text)
    width, height, mm, mm_y = map(int, dim.groups())
    actual = list(map(int, re.search(r'resolution:\s+(\d+)x(\d+)', text).groups()))
    if (width, height) != SCREEN or actual != [dpi, dpi]:
        raise RuntimeError(f'Unexpected Xvfb screen {dim.group()} {actual}')
    if xft:
        subprocess.run(['xrdb', '-nocpp', '-load', '-'], input=f'Xft.dpi: {xft}\n',
                       check=True, text=True, timeout=5)
    resources = smoke.capture('xrdb', '-query')
    Path('resources.txt').write_text(smoke.capture('xprop', '-root', 'RESOURCE_MANAGER') + resources)
    values = re.findall(r'^Xft\.dpi:\s*(\d+)', resources, re.M)
    if values != ([str(xft)] if xft else []):
        raise RuntimeError('Xft resource mismatch')
    physical = int(width*25.4/mm + .5)
    expected = (xft*100+48)//96 if xft else (physical*100//96 if physical >= 120 else 100)
    return dict(info, resolution=actual, pixels=SCREEN, millimeters=[mm, mm_y], xft=xft or None,
                expected_percent=expected)


def cached_percent(pid, exe):
    # Read only the SDK's scale integer in the child we just launched (unstripped PIE).
    proc = Path('/proc') / str(pid)
    if not (proc / 'exe').samefile(exe):
        raise RuntimeError('Unexpected process')
    symbol, = re.findall(r'^([0-9a-f]+) b zan_static_\d+_LinuxPlatform_cachedScale$',
                         smoke.capture('nm', exe), re.M)
    base, = [int(line.split('-')[0], 16) for line in (proc / 'maps').read_text().splitlines()
             if line.endswith(' ' + str(exe)) and int(line.split()[2], 16) == 0]
    with (proc / 'mem').open('rb', buffering=0) as memory:
        return struct.unpack('<i', os.pread(memory.fileno(), 4, base + int(symbol, 16)))[0]


def window():
    tree = smoke.capture('xwininfo', '-root', '-tree')
    Path('windows.txt').write_text(tree)
    xid, = re.findall(r'^\s+(0x\w+)\s+"ZanMind[^\"]*"', tree, re.M)
    info = smoke.capture('xwininfo', '-id', xid)
    Path('window.txt').write_text(info)
    if 'Map State: IsViewable' not in info:
        raise RuntimeError('Window not visible')
    return [int(re.search(label+r':\s+(-?\d+)', info).group(1))
            for label in ('Absolute upper-left X', 'Absolute upper-left Y', 'Width', 'Height')]


def frame(rect, filename, canvas):
    # Crop the private Xvfb XWD buffer to the measured client rectangle.
    x, y, w, h = rect
    data = Path('/tmp/home/Xvfb_screen0').read_bytes()
    hdr = struct.unpack_from('>25I', data)
    stride = SCREEN[0]*4
    if (hdr[1:6] != (7, 2, 24, *SCREEN) or hdr[7] != 0 or hdr[11:13] != (32, stride)
            or hdr[14:17] != (0xff0000, 0xff00, 0xff)):
        raise RuntimeError('Unsupported XWD format')
    start = hdr[0] + hdr[19]*12 + x*4 + y*stride
    rows = bytearray()
    for i in range(h):
        pos = start + i*stride
        pixels = data[pos:pos+w*4]
        row = bytearray(1+w*3)
        row[1::3], row[2::3], row[3::3] = pixels[2::4], pixels[1::4], pixels[0::4]
        rows.extend(row)

    def chunk(tag, body):
        return struct.pack('>I', len(body)) + tag + body + struct.pack('>I', zlib.crc32(tag+body))

    Path(filename).write_bytes(b'\x89PNG\r\n\x1a\n' + chunk(b'IHDR', struct.pack('>2I5B', w, h, 8, 2, 0, 0, 0))
                               + chunk(b'IDAT', zlib.compress(rows, 3)) + chunk(b'IEND', b''))
    # The light sample map should have side margins after Fit. Avoid the top
    # floating controls, bottom minimap and the adjacent panels' separators.
    left, top, cw, ch = canvas
    counts = []
    for col in (left+2, left+cw-3):
        marks = 0
        for line in range(top+ch//4, top+3*ch//4):
            pos = (w*3+1)*line + 1 + 3*col
            if min(rows[pos:pos+3]) < 190:
                marks += 1
        counts.append(marks)
    return {'levels': len(set(rows)), 'edge_marks': counts, 'sha256': smoke.digest(Path(filename))}


def wait_tree(app, stage, deadline):
    path = Path(stage+'.json')
    while time.monotonic() < deadline and app.poll() is None:
        try:
            return json.loads(path.read_bytes())['root']
        except (FileNotFoundError, json.JSONDecodeError):
            time.sleep(.05)
    raise RuntimeError(f'No completed {stage} tree, exit={app.poll()}')


def exercise(result, exe):
    failures = result['failures']
    env = dict(os.environ, ZAN_UI_SCRIPT=str(Path.cwd() / 'steps.txt'), ZAN_UI_OUT=str(Path.cwd()),
               ZAN_GUI_PLATFORM='x11', ZANMIND_LANG='en')
    for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'XDG_CACHE_HOME', 'XDG_DATA_HOME',
                'XDG_RUNTIME_DIR', 'TMPDIR'):
        path = Path('/tmp/profile') / key
        path.mkdir(parents=True, mode=0o700)
        env[key] = str(path)
    steps = list(smoke.instructions())
    steps.insert(steps.index('dump tree initial.json')+1, 'wait 1800')
    steps[-1:] = ['clickid BtnZoomFit', 'wait 500', 'redraw full', 'dump tree fit.json', 'wait 1500', 'quit']
    Path('steps.txt').write_text('\n'.join(steps)+'\n')
    with open('stdout.log', 'wb') as stdout, open('stderr.log', 'wb') as stderr:
        with subprocess.Popen([exe], env=env, stdin=subprocess.DEVNULL, stdout=stdout, stderr=stderr) as app:
            try:
                deadline = time.monotonic()+30
                initial = wait_tree(app, 'initial', deadline)
                rect = result['window'] = window()
                try:
                    result['cached_percent'] = cached_percent(app.pid, exe)
                except (OSError, ValueError, subprocess.SubprocessError, struct.error) as exc:
                    failures.append(f'SDK cachedScale unavailable: {exc}')
                for stage, filename in [('initial', 'client.png'), ('fit', 'fit.png')]:
                    root = initial if stage == 'initial' else wait_tree(app, stage, deadline)
                    canvas, = [n for n in smoke.walk(root) if n['kind'] == 'MindCanvas']
                    box = [canvas[k] for k in ('x', 'y', 'w', 'h')]
                    if not inside(rect, (0, 0, *SCREEN)) or not inside(box, (0, 0, *rect[2:])):
                        failures.append(f'{stage} window or canvas outside bounds')
                        continue
                    sample = result[stage+'_frame'] = frame(rect, filename, box)
                    if sample['levels'] <= 16:
                        failures.append(f'{stage} blank client')
                    if min(sample['edge_marks']) > 0:
                        failures.append(f'{stage} map reaches both edges, inspect {filename}')
                result['exit'] = app.wait(timeout=max(0, deadline-time.monotonic()))
            finally:
                if app.poll() is None:
                    app.kill()
                    app.wait()
    log = Path('results.log').read_text()
    if (result['exit'] or not re.search(r'DONE pass=\d+ fail=0 command_errors=0\b', log)
            or re.search(r'guard \(|Unhandled exception', Path('stderr.log').read_text(errors='replace'))):
        failures.append('Process or UI driver error')
    stages = result['stages'] = {}
    for stage in ('initial', *smoke.EXPECTED, 'fit'):
        data = measure(Path(stage+'.json'), [0, 0, *rect[2:]])
        stages[stage] = data
        failures.extend(f'{stage}: {msg}' for msg in data['errors'])
        if stage in smoke.EXPECTED and data['zoom'] != smoke.EXPECTED[stage]:
            failures.append(f"{stage} zoom: {data['zoom']}")
    if not stages['fit']['zoom'] or stages['fit']['zoom'] != stages['initial']['zoom']:
        failures.append('Fit did not restore the initial zoom')
    if result.get('cached_percent') != result['server']['expected_percent']:
        failures.append('SDK cache disagrees with display inputs')


def virtual(case, exe):
    result = {'case': case, 'failures': []}
    try:
        result.update(verify_source(exe))
        if result['sha256'] != os.environ.pop('DPI_EXPECTED_SHA256'):
            raise RuntimeError('ELF changed')
        result['server'] = display(*CASES[case])
        exercise(result, exe)
        if smoke.digest(exe) != result['sha256']:
            raise RuntimeError('ELF changed during case')
    except Exception as exc:
        result['failures'].append(f'{type(exc).__name__}: {exc}')
    save('metrics.json', result)


def compare(data, baseline):
    def sizes(run):
        boxes = run['stages']['initial']['rects']
        values = {'window': run['window'][2:]}
        for name in ('mindcanvas', 'MainToolbar', 'Open', 'Save', 'Settings', 'BtnZoomIn', 'BtnZoomOut'):
            values[name] = boxes[name][2:]
        return values

    before = sizes(baseline)
    measured = sizes(data)
    percent = data['server']['expected_percent']
    ratios = {}
    for name, dims in measured.items():
        ratios[name] = [round(b*100/a, 2) for a, b in zip(before[name], dims)]
        # The window and flexible canvas are observations, not fixed-size DPI rulers.
        axes = () if name in ('window', 'mindcanvas') else ((1,) if name == 'MainToolbar' else (0, 1))
        if any(abs(dims[i] - before[name][i]*percent/100) > 1 for i in axes):
            data['failures'].append(f'{name} size does not track {percent}%')
    data['size_percent_vs_96'] = ratios


def run(exe, source):
    out = Path(tempfile.mkdtemp(prefix='dpi-', dir=smoke.BASE))
    print(out, flush=True)
    report = {**source, 'script_sha256': smoke.digest(HERE),
              'smoke_sha256': smoke.digest(Path(smoke.__file__)), 'cases': {}, 'failures': []}
    for case, (dpi, _) in CASES.items():
        folder = out / case
        folder.mkdir()
        env = {'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8', 'ZAN_RUNTIME_CACHE_DIR': str(folder / 'cache'),
               'DPI_EXPECTED_SHA256': source['sha256'],
               'PARENT_NET': os.readlink('/proc/self/ns/net'), 'PARENT_MNT': os.readlink('/proc/self/ns/mnt')}
        # Keep the Xft resource when xrdb disconnects, only for this private server.
        script = smoke.ISOLATE.replace('1600x1000x24', f'3200x2000x24 -dpi {dpi} -noreset')
        child = ['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec', script, 'linux-dpi',
                 sys.executable, '-I', '-B', HERE, '--virtual', case, '--source', exe]
        data = {'failures': []}
        try:
            subprocess.run(child, env=env, cwd=folder, check=True, timeout=55)
            data = json.loads((folder / 'metrics.json').read_bytes())
            report['cases'][case] = data
            compare(data, report['cases']['dpi96'])
        except Exception as exc:
            data['failures'].append(f'Incomplete comparison: {exc}')
        report['cases'][case] = data
        report['failures'].extend(f'{case}: {msg}' for msg in data['failures'])
        print(case, data.get('window'), data.get('cached_percent'), data['failures'][:5], flush=True)
        save(out / 'report.json', report)
    try:
        if verify_source(exe) != source:
            report['failures'].append('ELF changed')
    except (ValueError, OSError) as exc:
        report['failures'].append(f'Final source check failed: {exc}')
    if report['cases']['dpi144'].get('stages') != report['cases']['xft144'].get('stages'):
        report['failures'].append('144 DPI and Xft.dpi 144 layouts differ')
    report['result'] = 'FAIL' if report['failures'] else 'PASS'
    save(out / 'report.json', report)
    print(report['result'], out / 'report.json')
    return int(bool(report['failures']))


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, default=BASELINE,
                        help=f'Linux x86-64 ELF with adjacent build.json (SDK {SDK_VERSION}, default: {BASELINE})')
    parser.add_argument('--virtual', choices=CASES, help=argparse.SUPPRESS)
    args = parser.parse_args()
    exe = args.source.resolve()
    if args.virtual:
        cwd = Path.cwd()
        if cwd.parent.parent != smoke.BASE or not cwd.parent.name.startswith('dpi-') or cwd.name != args.virtual:
            parser.error('Expected private DPI directory')
        virtual(args.virtual, exe)
    elif os.geteuid() == 0:
        parser.error('Run as a normal WSL user')
    else:
        try:
            source = verify_source(exe)
        except (ValueError, OSError) as exc:
            parser.error(str(exc))
        sys.exit(run(exe, source))

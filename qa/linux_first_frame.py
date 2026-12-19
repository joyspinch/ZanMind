"""Measure visible pixels and the first completed redraw on a private Xvfb display."""
import argparse
import json
import mmap
import os
from pathlib import Path
import resource
import struct
import subprocess
import sys
import tempfile
import time

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import linux_smoke as smoke


def visible(fb):
    header = struct.unpack_from('>25I', fb)
    if header[1:6] != (7, 2, 24, 1600, 1000) or header[12] != 6400:
        raise ValueError('Expected a 1600x1000 Xvfb screen')
    offset = header[0] + 12 * header[19]
    # Sample just the canvas, excluding window borders and chrome.
    return len({fb[offset + y*6400 + x*4] for y in range(360, 660, 10)
                for x in range(400, 1140, 10)}) > 16


def sample(exe, folder, cache, mode):
    folder.mkdir()
    env = dict(os.environ, ZAN_GUI_PLATFORM='x11', ZANMIND_LANG='en',
               ZAN_UI_SCRIPT=str(folder / 'steps.txt'), ZAN_UI_OUT=str(folder))
    if mode == 'cpu':
        env['ZAN_GUI_BACKEND'] = mode
    for key in ('HOME', 'XDG_CONFIG_HOME', 'XDG_RUNTIME_DIR', 'TMPDIR'):
        path = Path('/tmp') / folder.name / key
        path.mkdir(mode=0o700, parents=True)
        env[key] = str(path)
    cache.mkdir(exist_ok=True)
    env['XDG_CACHE_HOME'] = str(cache)
    had_cache = any(cache.iterdir())
    # Startup fit can change the zoom after the first paint. Reset after
    # measuring it so the interaction check has a known starting scale.
    (folder / 'steps.txt').write_text('redraw full\ndump tree initial.json\nwait 1000\n'
                                      'clickid BtnZoomReset\nwait 400\nredraw full\ndump tree reset.json\n'
                                      'clickid BtnZoomIn\nwait 400\nredraw full\ndump tree zoom.json\nquit\n')
    frame = folder / 'initial.png'
    initial = folder / 'initial.json'
    first = None
    screen = Path('/tmp/home/Xvfb_screen0')
    with screen.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as fb:
        if visible(fb):
            raise RuntimeError('Previous content still visible before launch')
    with (folder / 'stdout.log').open('wb') as out, (folder / 'stderr.log').open('wb') as err:
        start = time.monotonic()
        with subprocess.Popen([exe], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              stdout=out, stderr=err) as proc:
            try:
                # Remap after each launch. The X server may reset between clients.
                with screen.open('rb') as f, mmap.mmap(f.fileno(), 0, access=mmap.ACCESS_READ) as fb:
                    while time.monotonic() - start < 30 and proc.poll() is None:
                        if first is None and visible(fb):
                            first = time.monotonic() - start
                        if first is not None and initial.is_file():
                            redraw = time.monotonic() - start
                            break
                        time.sleep(.025)
                    else:
                        raise RuntimeError(f'No visible redraw in {folder.name}, exit={proc.poll()}')
                tree = smoke.capture('xwininfo', '-root', '-tree')
                (folder / 'windows.txt').write_text(tree)
                if 'ZanMind' not in tree or smoke.screenshot(frame) <= 16:
                    raise RuntimeError('Missing window or empty framebuffer')
                proc.wait(timeout=10)
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait()
    result = smoke.inspect_tree(initial)
    lines = (folder / 'results.log').read_text().splitlines()
    errors = (folder / 'stderr.log').read_text(errors='replace')
    if (proc.returncode or any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
            or lines[-2:] != ['quit', 'DONE pass=0 fail=0 command_errors=0']
            or lines.count('redraw full') != 3 or not result['canvas_visible']
            or smoke.inspect_tree(folder / 'reset.json')['zoom'] != '100%'
            or smoke.inspect_tree(folder / 'zoom.json')['zoom'] != '120%'):
        raise RuntimeError(f'Invalid driver result in {folder.name}')
    return dict(run=folder.name, mode=mode, cache_populated=had_cache, first_pixels_ms=round(first*1000),
                redraw_ms=round(redraw*1000), frame=smoke.digest(frame), canvas=result['canvas'],
                zoom=result['zoom'], child_window='(has no name): ()  1360x840+0+0' in tree)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--virtual', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    exe = args.source.resolve(strict=True)
    meta = json.loads(exe.with_name('build.json').read_bytes())
    if meta['renderer'] != 'auto' or smoke.digest(exe) != meta['sha256']:
        parser.error('Use an unmodified auto-renderer build')
    if not args.virtual:
        if os.geteuid() == 0:
            parser.error('Run as an unprivileged user')
        folder = Path(tempfile.mkdtemp(dir=smoke.BASE, prefix='first-frame-'))
        print(folder, flush=True)
        return subprocess.call(['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec',
                                smoke.ISOLATE, 'linux-first-frame', sys.executable, '-I', '-B',
                                HERE, '--virtual', '--source', exe], cwd=folder,
                               env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8',
                                    'PARENT_NET': os.readlink('/proc/self/ns/net'),
                                    'PARENT_MNT': os.readlink('/proc/self/ns/mnt')})
    root = Path.cwd()
    if root.parent != smoke.BASE or not root.name.startswith('first-frame-'):
        parser.error('Expected a private launch directory')
    report = dict(isolation=smoke.check_server(), sha256=meta['sha256'], script=smoke.digest(HERE),
                  smoke=smoke.digest(Path(smoke.__file__)), samples=[], complete=False)
    try:
        for pair, modes in enumerate((('auto', 'cpu'), ('cpu', 'auto')) * 2):
            for mode in modes:
                cache = Path('/tmp') / f'cache-{pair}-{mode}'
                for state in ('fresh', 'reuse'):
                    row = sample(exe, root / f'{pair}-{mode}-{state}', cache, mode)
                    report['samples'].append(row)
                    print(row, flush=True)
        if smoke.digest(exe) != meta['sha256']:
            raise RuntimeError('ELF changed')
        report['complete'] = True
    finally:
        (root / 'report.json').write_text(json.dumps(report, indent=2) + '\n')
    return 0


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    sys.exit(main())

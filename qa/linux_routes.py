"""Capture blocked connectors on an offline Xvfb display. No Pillow required on Linux."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
import linux_dpi as dpi
import linux_smoke as smoke
from route_fixture import fixture

FONT_OVERLAY = """
mkdir /tmp/base-fonts
mount --bind /usr/share/fonts /tmp/base-fonts
mount -t tmpfs -o nosuid,nodev,noexec tmpfs /usr/share/fonts
cp -R /tmp/base-fonts/. /usr/share/fonts/
dpkg-deb --extract "$FONT_DEB" /tmp/font-package
cp -R /tmp/font-package/usr/share/fonts/. /usr/share/fonts/
"""


def capture(exe, case):
    server = dpi.display(144, 0)
    folder = Path.cwd()
    source = dpi.verify_source(exe)
    document = folder / 'test.xmind'
    document.write_bytes(fixture(case == 'branch', case == 'offset'))
    # Wait for the zoom percentage to fade before comparing complete frames.
    steps = ['wait 1400', 'redraw full', 'clickid BtnZoomFit', 'wait 2200']
    for i in range(3 if case == 'branch' else 1):
        if i:
            steps.extend(['click 766 353', 'wait 500'])
        steps.extend(['move 4 4', 'redraw full', f'dump pixels map{i}.zpx', f'dump tree map{i}.json'])
    script = folder / 'steps.txt'
    script.write_text('\n'.join([*steps, 'quit', '']), encoding='utf-8')
    env = dict(os.environ, ZAN_UI_SCRIPT=str(script), ZAN_UI_OUT=str(folder), ZAN_GUI_PLATFORM='x11',
               ZANMIND_LANG='zh-CN', XDG_CONFIG_HOME='/tmp/home', XDG_CACHE_HOME='/tmp/home',
               XDG_STATE_HOME='/tmp/home')
    with (folder / 'stderr.log').open('xb') as out:
        proc = subprocess.run([exe, document], env=env, stdout=out, stderr=subprocess.STDOUT,
                              stdin=subprocess.DEVNULL, timeout=35)
    files = ['test.xmind', 'steps.txt', 'results.log', 'stderr.log']
    for i in range(3 if case == 'branch' else 1):
        files.extend([f'map{i}.zpx', f'map{i}.json'])
    record = dict(server=server, case=case, elf=source['sha256'], exit=proc.returncode,
                  files={name: smoke.digest(folder / name) for name in files})
    if 'FONT_DEB' in os.environ:
        package = Path(os.environ['FONT_DEB'])
        names = smoke.capture('fc-list', ':lang=zh', 'file', 'family').splitlines()
        if not names or smoke.digest(package) != os.environ['FONT_SHA256']:
            raise ValueError('Missing Chinese font or changed package')
        record['font'] = dict(package=smoke.capture('dpkg-deb', '-f', package, 'Package').strip(),
                              sha256=smoke.digest(package), faces=sorted(names))
    dpi.save('metrics.json', record)
    if (proc.returncode or document.read_bytes() != fixture(case == 'branch', case == 'offset')
            or dpi.verify_source(exe) != source or b'DONE pass=0 fail=0 command_errors=0' not in Path('results.log').read_bytes()):
        raise RuntimeError(f'Incomplete route recording in {folder}')


def run(exe, font=None, checksum=None):
    source = dpi.verify_source(exe)
    root = Path(tempfile.mkdtemp(prefix='routes-', dir=smoke.BASE))
    print(root, flush=True)
    for case in ('branch', 'ports', 'offset'):
        folder = root / case
        folder.mkdir()
        env = dict(PATH='/usr/bin:/bin', LC_ALL='C.UTF-8', PARENT_NET=os.readlink('/proc/self/ns/net'),
                   PARENT_MNT=os.readlink('/proc/self/ns/mnt'))
        script = smoke.ISOLATE.replace('1600x1000x24', '3200x2000x24 -dpi 144 -noreset')
        if font:
            if smoke.digest(font) != checksum:
                raise ValueError('Unexpected font package checksum')
            env.update(FONT_DEB=str(font.resolve(strict=True)), FONT_SHA256=checksum)
            script = script.replace('exec xvfb-run', FONT_OVERLAY + '\nexec xvfb-run')
        subprocess.run(['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec', script, 'routes',
                        sys.executable, '-I', '-B', HERE, '--source', exe, '--virtual', case],
                       env=env, cwd=folder, check=True, timeout=50)
        record = json.loads((folder / 'metrics.json').read_bytes())
        if record['elf'] != source['sha256']:
            raise RuntimeError('Different Linux programs')
        print('Captured', case, record['files']['map0.zpx'], flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--font-deb', type=Path, help='Test an official font package in a temporary mount')
    parser.add_argument('--font-sha256', help='Expected digest from the distribution package index')
    parser.add_argument('--virtual', choices=('ports', 'branch', 'offset'), help=argparse.SUPPRESS)
    args = parser.parse_args()
    binary = args.source.resolve(strict=True)
    if args.virtual:
        capture(binary, args.virtual)
    else:
        if bool(args.font_deb) != bool(args.font_sha256):
            parser.error('Supply both --font-deb and --font-sha256')
        run(binary, args.font_deb, args.font_sha256)

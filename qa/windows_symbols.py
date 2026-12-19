"""Rebuild a local unsigned Windows candidate with a matching private LLD map."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import struct
import subprocess
import sys
import tarfile
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qa'))
from verify_delivery import load, require, sha, verified


def build(sdk, release):
    win = load(release / 'release.json')
    require(not win['signed'], 'Expected an unsigned local build')
    inputs = win['inputs']
    compiler = sdk / 'toolchain/zanc.exe'
    linker = sdk / 'toolchain/ld.lld.exe'
    require(sha(compiler) == inputs['sdk/compiler'] and sha(linker) == inputs['sdk/toolchain/ld.lld.exe']
            and sha(sdk / 'sdk-bootstrap-candidate.json') == inputs['sdk/sdk-bootstrap-candidate.json'],
            'Different SDK')
    name, = [key for key in win['packages'] if key.endswith('.zip')]
    require(Path(name).name == name, 'Invalid ZIP path')
    verified(release / name, win['packages'][name])
    with zipfile.ZipFile(release / name) as book:
        tested = book.read('ZanMind.exe')
    require(hashlib.sha256(tested).hexdigest() == win['testedExe'], 'Unexpected portable EXE')
    header, = struct.unpack_from('<I', tested, 60)
    require(tested[header:header+6] == b'PE\0\0\x64\x86', 'Expected x64 PE')
    stamp, = struct.unpack_from('<I', tested, header+8)
    out = Path(tempfile.mkdtemp(prefix='windows-symbols-', dir=ROOT / 'build/test_artifacts'))
    print(out, flush=True)
    cache = out / 'rt'
    cache.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZAN_', 'LLD_'))}
    env.update(ZAN_RUNTIME_CACHE_DIR=str(cache), LLD_REPRODUCE=str(out / 'link.tar'), ZAN_LINK_ECHO='1')
    sources = [p for base in ('packages/Zan.MindMap/src', 'packages/Zan.Gui.MindMap/src', 'src')
               for p in sorted((ROOT / base).rglob('*.zan'), key=lambda path: path.as_posix().lower())]
    icons = sdk / 'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'
    html = ROOT / 'src/ZanMindApp.html'
    icon = ROOT / 'assets/ZanMind.ico'
    for path in [*sources, html, icon]:
        require(sha(path) == inputs[path.relative_to(ROOT).as_posix()], f'Changed input {path}')
    command = [compiler, *(p.as_posix() for p in sources), '--auto-stdlib',
               '--embed', html.as_posix() + '=ZanMindApp.html', '--embed', icons.as_posix() + '=icons/tabler.json',
               '-o', (out / 'ZanMind.exe').as_posix(), '--icon', icon, '--publish', '--strip', '--subsystem', 'windows']
    with (out / 'build.log').open('xb') as log:
        subprocess.run(command, cwd=ROOT, env=env, stdout=log, stderr=subprocess.STDOUT, check=True, timeout=600)
    # Only replay inputs created by this invocation. Keep the installed SDK and release untouched.
    fresh = (out / 'ZanMind.exe').read_bytes()
    require(fresh[:header+8] == tested[:header+8] and fresh[header+12:] == tested[header+12:],
            'Rebuild differs outside the PE timestamp')
    with tarfile.open(out / 'link.tar', 'r:') as archive:
        require(all(item.isfile() and item.name.startswith('link/') for item in archive), 'Unexpected link files')
        archive.extractall(out, filter='data')
    env.pop('LLD_REPRODUCE')
    subprocess.run([linker, '-flavor', 'link', '@response.txt', f'/timestamp:{stamp}', '/lldmap:ZanMind.map'],
                   cwd=out / 'link', env=env, check=True, timeout=120)
    require((out / 'link/ZanMind.exe').read_bytes() == tested, 'Map belongs to a different program')
    report = dict(program=win['testedExe'], timestamp=stamp, compiler=sha(compiler), linker=sha(linker),
                  files={name: sha(out / name) for name in ('build.log', 'link.tar', 'ZanMind.exe',
                         'link/response.txt', 'link/ZanMind.exe', 'link/ZanMind.map')})
    (out / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Identical executable', report['program'], 'map', report['files']['link/ZanMind.map'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--release', type=Path, required=True)
    args = parser.parse_args()
    build(args.sdk.resolve(strict=True), args.release.resolve(strict=True))

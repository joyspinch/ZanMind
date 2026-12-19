"""Run python tests/test_save_conflict.py [path-to-MindMapTests-executable]."""
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile


ROOT = Path(__file__).resolve().parents[1]


def compile_core(work):
    suffix = '.exe' if os.name == 'nt' else ''
    compiler = os.getenv('ZANC') or shutil.which('zanc')
    if not compiler:
        sdk = ROOT.parent / 'zan-lang' / 'build'
        compiler = next((sdk / (name + suffix) for name in ('zanc', 'zanc2')
                         if (sdk / (name + suffix)).is_file()), None)
    if not compiler:
        raise RuntimeError('Set ZANC or add zanc to PATH')
    package = ROOT / 'packages' / 'Zan.MindMap'
    sources = sorted((package / 'src').rglob('*.zan')) + [package / 'tests/MindMapTests.zan']
    exe = work / ('core' + suffix)
    subprocess.run([compiler, *(path.as_posix() for path in sources), '--auto-stdlib',
                    '-g', '--checked', '--strict-runtime', '--strict-throws', '-o', exe.name],
                   cwd=work, check=True)
    return exe


def run_workers(exe, folder, names, busy=False, create_only=False):
    folder.mkdir()
    path = folder / '共享.xmind'
    original = b'[{"id":"s","rootTopic":{"id":"r","title":"original"}}]' + b' ' * 131072
    path.write_bytes(original)
    lock = folder / '.zanmind-共享.xmind.lock'
    if not create_only:
        lock.write_bytes(b'preserve')
    processes = {}

    def start(name):
        mode = '--create-worker' if create_only else '--save-worker'
        processes[name] = subprocess.Popen([exe, mode, name], cwd=folder,
                                           creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0))

    try:
        if busy:
            start('holder')
        for name in names:
            start(name)
        deadline = time.monotonic() + 15
        for name, child in processes.items():
            while not (folder / f'{name}.ready').exists():
                if child.poll() is not None or time.monotonic() >= deadline:
                    raise AssertionError(f'{name} failed to reach barrier, exit={child.poll()}')
                time.sleep(.01)
        # Every writer has loaded exactly the same version.
        (folder / 'go').touch()
        results = {name: processes[name].wait(timeout=15) for name in names}
        if busy:
            assert set(results.values()) == {3} and path.read_bytes() == original, results
            assert processes['holder'].poll() is None
            processes['holder'].kill()
            processes['holder'].wait(timeout=5)
            start('retry')
            results['retry'] = processes['retry'].wait(timeout=15)
        assert sorted(results.values()) == [0] + [3] * (len(results) - 1), results
        winner = next(name for name, code in results.items() if code == 0)
        target = folder / '唯一.xmind' if create_only else path
        with zipfile.ZipFile(target) as archive:
            assert archive.testzip() is None
            assert json.loads(archive.read('content.json'))[0]['rootTopic']['title'] == winner
        if create_only:
            assert path.read_bytes() == original
            assert not list(folder.glob('.zanmind-*.lock'))
        else:
            assert lock.read_bytes() == b'preserve'
        assert not list(folder.glob('.zanmind-*.tmp'))
        print(f'PASS {folder.name} {results}', flush=True)
    finally:
        for child in processes.values():
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def test_save_conflict(executable=None, *, parent=None):
    parent = ROOT / 'build' if parent is None else Path(parent).resolve(strict=True)
    parent.mkdir(exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='conflict-', dir=parent) as tmp:
        work = Path(tmp)
        print('Conflict filesystem', work, flush=True)
        exe = Path(executable).resolve() if executable else compile_core(work)
        run_workers(exe, work / 'busy-and-crash', ['blocked'], busy=True)
        for i in range(8):
            run_workers(exe, work / f'race-{i}', ['one', 'two', 'three', 'four'])
            run_workers(exe, work / f'create-{i}', ['one', 'two', 'three', 'four'], create_only=True)


if __name__ == '__main__':
    import argparse
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('executable', nargs='?')
    parser.add_argument('--parent', type=Path, help='Existing test directory, e.g. /tmp on native WSL2 ext4')
    test_save_conflict(**vars(parser.parse_args()))

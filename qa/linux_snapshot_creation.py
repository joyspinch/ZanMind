"""Exercise snapshot creation and deletion on an isolated Linux tmpfs and Xvfb display."""
import argparse
import json
import os
from pathlib import Path
import random
import resource
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
from linux_smoke import BASE, ISOLATE, check_server, digest
from snapshot_creation import exercise
from snapshot_transaction import archive, check, click, desktop_process, environment, interruption, wait_for
from verify_delivery import transaction_session


def deletion(exe, folder, mode):
    history = folder / 'ZanMind/snapshots'
    history.mkdir(parents=True)
    index, path = history / 'index.json', history / 'old.xmind'
    original = archive(path, 'Existing snapshot')
    record = dict(id='old', label='Existing', timestamp='2026-12-19', topicCount=2,
                  archiveSha256=digest(path), extra={'keep': True})
    index.write_text(json.dumps([record]), encoding='utf-8')
    (folder / 'before.json').write_bytes(index.read_bytes())
    (folder / 'before.xmind').write_bytes(original)
    doc = path
    if mode != 'active':
        doc = folder / 'other.xmind'
        archive(doc, 'Other')
    target = {'index-busy': index, 'archive-busy': path}.get(mode)
    # Holding an open descriptor alone does not prevent unlink/rename on Linux.
    # A private bind mount makes the selected directory entry busy until umount.
    if target:
        subprocess.run(['mount', '--bind', target, target], check=True)
        mount = next(line for line in Path('/proc/self/mountinfo').read_text().splitlines()
                     if line.split()[4] == str(target))
        (folder / 'mount.txt').write_text(mount)
    for stage in (['attempt', 'retry'] if target else ['attempt']):
        out = folder / stage
        env = environment(folder, out, click('SnapshotDelete0'))
        with desktop_process([exe, doc], env, out) as proc:
            proc.wait(timeout=25)
        kept = stage == 'attempt'
        transaction_session(out, 'SnapshotDelete0', True, kept)
        state = dict(visible=kept, exists=path.exists(), records=json.loads(index.read_bytes()))
        if path.exists():
            state['sha256'] = digest(path)
        (out / 'state.json').write_text(json.dumps(state, indent=2))
        check(state['exists'] == kept and state['records'] == ([record] if kept else [])
              and (not kept or path.read_bytes() == original) and not list(history.glob('.zanmind-*.tmp')),
              f'Wrong history after {mode} {stage}')
        if kept and target:
            subprocess.run(['umount', target], check=True)


def run_deletion(exe):
    report = dict(environment=check_server(), sha256=digest(exe), passed=[], failures={})
    base = Path(tempfile.mkdtemp(dir='/tmp', prefix='deletion-'))
    for mode in ('index-busy', 'active', 'archive-busy', 'kill-before-delete', 'simulate-after-delete', 'simulate-legacy'):
        try:
            if mode in ('index-busy', 'archive-busy', 'active'):
                deletion(exe, base / mode, mode)
            else:
                interruption(exe, base, mode)
            report['passed'].append(mode)
            print('PASS', mode, flush=True)
        except Exception as error:
            report['failures'][mode] = repr(error)
            print('FAIL', mode, repr(error), flush=True)
        finally:
            shutil.copytree(base / mode, Path.cwd() / mode, symlinks=True, copy_function=shutil.copyfile,
                            ignore=shutil.ignore_patterns('.cache'))
    report['final_sha256'] = digest(exe)
    Path('report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return int(bool(report['failures']) or report['sha256'] != report['final_sha256'])


def full_disk(exe, folder, blocks):
    history = folder / 'ZanMind/snapshots'
    history.mkdir(parents=True)
    limit = 1024**2
    subprocess.run(['mount', '-t', 'tmpfs', '-o', f'size={limit},nodev,nosuid', 'tmpfs', history], check=True)
    stats = os.statvfs(history)
    check(history.is_mount() and stats.f_blocks * stats.f_frsize <= limit, 'Expected bounded tmpfs')
    old = history / 'old.xmind'
    archive(old, 'Existing')
    record = dict(id='old', label='Old', timestamp='2026-12-19', topicCount=2,
                  archiveSha256=digest(old), extra={'keep': True})
    index = history / 'index.json'
    index.write_text(json.dumps([record]), encoding='utf-8')
    source = folder / 'working.xmind'
    archive(source, 'Retry')
    data = random.Random(5).randbytes(128 * 1024)
    with zipfile.ZipFile(source, 'a') as book:
        book.writestr('resources/probe.dat', data)
    original = digest(source)
    out = folder / 'attempt'
    steps = click('SnapshotTake') + ['dump tree failed.json', 'wait 2500'] + click('SnapshotTake')
    env = environment(folder, out, steps)
    filler = history / 'filler'
    size = (os.statvfs(history).f_bavail - blocks) * stats.f_frsize
    check(0 < size <= limit, 'Unexpected free space')
    filler.write_bytes(bytes(size))
    check(os.statvfs(history).f_bavail == blocks, 'Could not set disk pressure')
    before = index.stat().st_ino
    with desktop_process([exe, source], env, out) as proc:
        wait_for(proc, lambda: (out / 'failed.json').exists())
        failed = index.stat().st_ino
        (folder / 'failed-index.json').write_bytes(index.read_bytes())
        check(json.loads(index.read_bytes()) == [record] and digest(old) == record['archiveSha256']
              and list(history.glob('*.xmind')) == [old] and not list(history.glob('*.tmp')),
              'Space error changed history or left partial data')
        check((failed != before) == (blocks > 0), 'Expected distinct reservation and archive failures')
        filler.unlink()
        proc.wait(timeout=20)
    events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
    errors = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(proc.returncode == 0 and events.count('clickid @SnapshotTake (retained)') == 2
          and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
          and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')), 'Invalid disk retry')
    records = json.loads(index.read_bytes())
    check(len(records) == 2 and records[1] == record and digest(old) == record['archiveSha256']
          and digest(source) == original and not list(history.glob('*.tmp')), 'Original or retry lost')
    saved = history / (records[0]['id'] + '.xmind')
    check(digest(saved) == records[0]['archiveSha256'] and 'zanMindPendingCreation' not in records[0],
          'Retry was not finalized')
    with zipfile.ZipFile(saved) as book:
        check(book.testzip() is None and book.read('resources/probe.dat') == data, 'Truncated resource')
    return dict(blocks=blocks, block_bytes=stats.f_frsize, total_bytes=stats.f_blocks * stats.f_frsize,
                before_inode=before, failed_inode=failed, input=original, saved=digest(saved))


def run(exe):
    report = dict(environment=check_server(), sha256=digest(exe), cases={}, failures={})
    base = Path(tempfile.mkdtemp(dir='/tmp', prefix='creation-'))
    for mode in ('kill-before-publish', 'simulate-published', 'simulate-replaced', 'simulate-conflict',
                 'disk-0', 'disk-2'):
        try:
            if mode.startswith('disk-'):
                report.setdefault('disk', {})[mode] = full_disk(exe, base / mode, int(mode[-1]))
            else:
                report['cases'][mode] = exercise(exe, base, mode)
            print('PASS', mode, flush=True)
        except Exception as exc:
            report['failures'][mode] = repr(exc)
            print('FAIL', mode, exc, flush=True)
        finally:
            shutil.copytree(base / mode, Path.cwd() / mode, symlinks=True, copy_function=shutil.copyfile)
    report['final_sha256'] = digest(exe)
    (Path.cwd() / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    return int(bool(report['failures']) or report['sha256'] != report['final_sha256'])


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--deletion', action='store_true')
    parser.add_argument('--virtual', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    source = args.source.resolve(strict=True)
    with source.open('rb') as stream:
        header = stream.read(20)
    if not header.startswith(b'\x7fELF\x02\x01') or header[18:20] != b'\x3e\x00' or not os.access(source, os.X_OK):
        parser.error('Expected executable x86-64 ELF')
    prefix = 'snapshot-transaction-' if args.deletion else 'snapshot-creation-'
    if args.virtual and Path.cwd().parent == BASE and Path.cwd().name.startswith(prefix):
        sys.exit(run_deletion(source) if args.deletion else run(source))
    if args.virtual or os.geteuid() == 0:
        parser.error('Run as a normal Linux user')
    out = tempfile.mkdtemp(dir=BASE, prefix=prefix)
    print(out, flush=True)
    sys.exit(subprocess.call(['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec',
                              ISOLATE, 'linux-snapshot', sys.executable, '-I', '-B', HERE, '--virtual',
                              '--source', source, *(['--deletion'] if args.deletion else [])],
                             cwd=out, env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8',
                                           'PARENT_NET': os.readlink('/proc/self/ns/net'),
                                           'PARENT_MNT': os.readlink('/proc/self/ns/mnt')}))

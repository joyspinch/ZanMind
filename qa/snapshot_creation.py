"""Windows snapshot publication tests. Use a private desktop and disposable profiles."""
import argparse
import json
import os
from pathlib import Path
import random
import sys
import tempfile
import time
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from snapshot_transaction import (ROOT, archive, check, click, desktop_name, desktop_process, digest,
                                  environment, wait_for)


def interrupt(exe, folder, index):
    source = folder / 'large.xmind'
    archive(source, 'Interrupted creation')
    # Incompressible data makes the interval between reservation and rename observable.
    with zipfile.ZipFile(source, 'a') as book:
        book.writestr('resources/probe.dat', random.Random(391).randbytes(32 * 1024**2))
    original = digest(source)
    out = folder / 'interrupted'
    env = environment(folder, out, ['wait 900'] + click('SnapshotTake'))
    with desktop_process([exe, source], env, out) as proc:
        wait_for(proc, lambda: (out / 'before.json').exists())
        deadline = time.monotonic() + 35
        # Checking existence avoids interfering with the atomic index replacement.
        while proc.poll() is None and time.monotonic() < deadline:
            if index.exists():
                break
            time.sleep(.001)
        else:
            raise ValueError('No index reservation observed')
    status = json.loads((out / 'exit.json').read_bytes())
    check(status['killed'] and status['pid'] == proc.pid and status['exit'] != 0,
          'Expected termination of the disposable writer')
    check(not list(index.parent.glob('*.xmind')), 'Missed the interval before archive publication')
    check(digest(source) == original, 'Source changed during interruption')
    return original


def exercise(exe, base, mode):
    folder = base / mode
    history = folder / 'ZanMind/snapshots'
    history.mkdir(parents=True)
    index = history / 'index.json'
    source = folder / 'working.xmind'
    archive(source, 'Independent file')
    receipt = dict(input=digest(source))
    if mode == 'kill-before-publish':
        receipt['large'] = interrupt(exe, folder, index)
    else:
        path = history / 'old.xmind'
        archive(path, 'Published')
        checksum = digest(path)
        pending = dict(id='old', label='Old', timestamp='2026-12-19', topicCount=2,
                       archiveSha256=checksum, zanMindPendingCreation=checksum, extra={'keep': True})
        if mode == 'simulate-replaced':
            archive(path, 'External edit')
        elif mode == 'simulate-conflict':
            pending['zanMindPendingRemoval'] = checksum
        # An older unmarked entry may be temporarily unavailable. Keep all metadata.
        legacy = dict(id='legacy', label='Old', timestamp='2026-01-01', topicCount=2, extra={'keep': True})
        index.write_bytes(json.dumps([pending, legacy]).encode())
        receipt['old'] = digest(path)
    (folder / 'reserved.json').write_bytes(index.read_bytes())
    reserved = json.loads(index.read_bytes())
    receipt['staged'] = {p.name: digest(p) for p in history.glob('*.tmp')}
    out = folder / 'restart'
    env = environment(folder, out, click('SnapshotTake'))
    with desktop_process([exe, source], env, out) as proc:
        proc.wait(timeout=25)
    events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
    errors = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(proc.returncode == 0 and 'clickid @SnapshotTake (retained)' in events
          and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
          and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')), 'Invalid restart')
    check(receipt['input'] == digest(source) and
          receipt['staged'] == {p.name: digest(p) for p in history.glob('*.tmp')}, 'Changed source or staging file')
    if 'old' in receipt:
        check(receipt['old'] == digest(history / 'old.xmind'), 'Recovered over another file')
    records = json.loads(index.read_bytes())
    if mode == 'simulate-conflict':
        check(index.read_bytes() == (folder / 'reserved.json').read_bytes()
              and list(history.glob('*.xmind')) == [history / 'old.xmind'], 'Modified conflicting index')
    else:
        pending = reserved[0]
        check(pending.pop('zanMindPendingCreation', '') == pending['archiveSha256'], 'Missing creation intent')
        check(records and records[1:] == (reserved if 'old' in receipt else []), 'Wrong history after restart')
        check('zanMindPendingCreation' not in records[0] and
              digest(history / (records[0]['id'] + '.xmind')) == records[0]['archiveSha256'],
              'New snapshot not finalized')
    return receipt


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'build/ZanMind.exe')
    args = parser.parse_args()
    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py')
    program = args.exe.resolve(strict=True)
    base = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix='snapshot-creation-'))
    print(base, flush=True)
    report = dict(sha256=digest(program), cases={}, failures={})
    for mode in ('kill-before-publish', 'simulate-published', 'simulate-replaced', 'simulate-conflict'):
        try:
            report['cases'][mode] = exercise(program, base, mode)
            print('PASS', mode, flush=True)
        except ValueError as exc:
            report['failures'][mode] = str(exc)
            print('FAIL', mode, exc, flush=True)
    report['final_sha256'] = digest(program)
    (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    sys.exit(int(bool(report['failures']) or report['sha256'] != report['final_sha256']))

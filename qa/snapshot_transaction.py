"""Test the boundary between snapshot index updates and file removal on Windows."""
import argparse
from contextlib import nullcontext
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
from save_identity import check, digest
from test_recovery import archive, click, desktop_process, wait_for
from windows_desktop import desktop_name


def environment(folder, out, steps):
    out.mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for var in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME'):
        env[var] = str(folder)
    script = out / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en', ZAN_UI_OUT=str(out))
    commands = ['wait 2600', 'redraw full'] + click('BtnSnapshots') + ['dump tree before.json']
    script.write_text('\n'.join(commands + steps + ['dump tree after.json', 'quit', '']), encoding='utf-8')
    return env


def exercise(exe, base, mode):
    folder = base / mode
    history = folder / 'ZanMind/snapshots'
    history.mkdir(parents=True)
    index = history / 'index.json'
    sid = '1797625600000-' + str(uuid4())
    path = history / (sid + '.xmind')
    original = archive(path, 'Existing snapshot')
    record = dict(id=sid, label='Existing', timestamp='2026-12-19', topicCount=2,
                  archiveSha256=digest(path), extra={'keep': True})
    data = json.dumps([record]).encode()
    index.write_bytes(data)
    (folder / 'before.json').write_bytes(data)
    (folder / 'before.xmind').write_bytes(original)
    if mode == 'active':
        doc = history / (sid.upper() + '.XMIND')
        check(doc.samefile(path), 'Case-insensitive Windows directory required')
    else:
        doc = folder / 'other.xmind'
        archive(doc, 'Other')

    def session(key):
        out = folder / key
        env = environment(folder, out, click('SnapshotDelete0'))
        with desktop_process([str(exe), str(doc)], env, out) as proc:
            proc.wait(timeout=22)
        errors = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
        check(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
              and 'clickid @SnapshotDelete0 (retained)' in events and events[-1] == 'DONE pass=0 fail=0 command_errors=0',
              f'Incomplete desktop session {out.name}')
        controls = json.loads((out / 'after.json').read_bytes())['inputTargets']
        visible = any(c['name'] == 'SnapshotRestore0' and c['visible'] and c['enabled'] for c in controls)
        state = dict(visible=visible, exists=path.exists(), records=json.loads(index.read_bytes()))
        if path.exists():
            state['sha256'] = digest(path)
        (out / 'state.json').write_text(json.dumps(state, indent=2), encoding='utf-8')
        check(not list(history.glob('.zanmind-*.tmp')), 'Unexpected temporary file')
        return state

    # An open file permits reading but prevents replacement via MoveFileExW.
    held = index if mode == 'index-busy' else path if mode == 'archive-busy' else None
    with held.open('rb') if held else nullcontext():
        state = session('attempt')
    check(state['exists'] and state['visible'] and path.read_bytes() == original and state['records'] == [record],
          f'{mode}: lost snapshot, changed index or hidden entry')
    if held:
        state = session('retry')
        check(not state['exists'] and not state['visible'] and not state['records'], 'Retry failed')


def interruption(exe, base, mode):
    folder = base / mode
    history = folder / 'ZanMind/snapshots'
    history.mkdir(parents=True)
    index = history / 'index.json'
    doc = folder / 'working.xmind'
    source = archive(doc, 'Working document')
    path = history / 'old.xmind'
    archive(path, 'Existing snapshot')
    if mode == 'kill-before-delete':
        # Give the observer time to see the durable intent during the digest check.
        with zipfile.ZipFile(path, 'a') as book:
            book.writestr('resources/large.dat', bytes(32 * 1024 * 1024))
    original_hash = digest(path)
    record = dict(id='old', label='Existing', timestamp='2026-12-19', topicCount=2, extra={'keep': True})
    if mode != 'simulate-legacy':
        record['archiveSha256'] = original_hash
    pending = dict(record, zanMindPendingRemoval=original_hash)
    if mode == 'kill-before-delete':
        index.write_text(json.dumps([record]))
        initial_size = index.stat().st_size
        out = folder / 'interrupted'
        env = environment(folder, out, ['wait 1200'] + click('SnapshotDelete0'))
        with desktop_process([str(exe), str(doc)], env, out) as proc:
            wait_for(proc, lambda: (out / 'before.json').exists())
            deadline = time.monotonic() + 8
            while proc.poll() is None and time.monotonic() < deadline:
                # Opening the index for reading denies FILE_SHARE_DELETE on
                # Windows and can block the very rename we are testing.
                # The pending record grows this fixture. Verify its complete
                # contents below, once the writer has actually been stopped.
                if index.stat().st_size > initial_size:
                    # desktop_process terminates just this child on context
                    # exit and records the forced termination in exit.json.
                    break
                time.sleep(.003)
            else:
                raise ValueError(f'Did not observe durable intent (exit={proc.poll()}, '
                                 f'index bytes={index.stat().st_size}, archive exists={path.exists()})')
        status = json.loads((out / 'exit.json').read_bytes())
        check(status['killed'] and status['pid'] == proc.pid and status['exit'] != 0,
              'Missing forced termination receipt')
        check(path.exists() and digest(path) == original_hash, 'Did not interrupt before removal')
    else:
        # Simulate an interrupted legacy operation or a crash after File.Delete.
        if mode == 'simulate-after-delete':
            path.unlink()
        index.write_text(json.dumps([pending]))
    check(json.loads(index.read_bytes()) == [pending], 'Missing pending record')
    (folder / 'pending.json').write_bytes(index.read_bytes())
    out = folder / 'restart'
    env = environment(folder, out, click('SnapshotTake'))
    with desktop_process([str(exe), str(doc)], env, out) as proc:
        proc.wait(timeout=25)
    events = (out / 'results.log').read_text(encoding='utf-8').splitlines()
    errors = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
          and 'clickid @SnapshotTake (retained)' in events and events[-1] == 'DONE pass=0 fail=0 command_errors=0',
          'Failed to create a snapshot after restart')
    buttons = {c['name'] for c in json.loads((out / 'before.json').read_bytes())['inputTargets']
               if c['visible'] and c['enabled']}
    kept = mode != 'simulate-after-delete'
    check(('SnapshotRestore0' in buttons) == kept, 'Unexpected history on restart')
    records = json.loads(index.read_bytes())
    check(records[1:] == ([record] if kept else []) and path.exists() == kept, 'Wrong recovered history')
    check(doc.read_bytes() == source and (not kept or digest(path) == original_hash), 'Source changed')
    check(digest(history / (records[0]['id'] + '.xmind')) == records[0]['archiveSha256'], 'Wrong new snapshot')
    check(not list(history.glob('.zanmind-*.tmp')), 'Unreleased temporary file')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'build/ZanMind.exe')
    args = parser.parse_args()
    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py')
    program = args.exe.resolve(strict=True)
    base = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix='snapshot-transaction-'))
    print(base, flush=True)
    report = dict(sha256=digest(program), passed=[], failures={})
    for mode in ('index-busy', 'active', 'archive-busy', 'kill-before-delete', 'simulate-after-delete', 'simulate-legacy'):
        try:
            if mode in ('kill-before-delete', 'simulate-after-delete', 'simulate-legacy'):
                interruption(program, base, mode)
            else:
                exercise(program, base, mode)
            report['passed'].append(mode)
            print('PASS', mode, flush=True)
        except ValueError as error:
            report['failures'][mode] = str(error)
            print('FAIL', mode, error, flush=True)
    report['final_sha256'] = digest(program)
    (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    sys.exit(int(bool(report['failures']) or report['final_sha256'] != report['sha256']))

"""Run ZanMind only in an isolated profile. Kill only our disposable crash process."""
from contextlib import contextmanager
import json
import os
from pathlib import Path
import subprocess
import tempfile
import time
from uuid import uuid4
import zipfile
import zlib

from test_ai import EXE, OUTPUT, ROOT, desktop_process
from test_layout import controls
from test_workflows import click, read_root, targets


def archive(path, title, marker='task-0', invalid_manifest=False):
    child = {'id': 'todo', 'title': 'Recovery probe', 'markers': [{'markerId': marker}]}
    root = {'id': 'root', 'title': title, 'children': {'attached': [child]}}
    with zipfile.ZipFile(path, 'w') as book:
        book.writestr(zipfile.ZipInfo('content.json'), json.dumps([{'id': 'sheet', 'title': title, 'rootTopic': root}]))
        if invalid_manifest:
            # Loaded as a resource. Rejected by BuildManifestJson on the next save.
            book.writestr('manifest.json', '{"file-entries":[]}')
    return path.read_bytes()


def lock_path(path):
    return path.with_suffix('.xmind.lock')


@contextmanager
def hold_lock(path):
    # Zan opens with share mode zero on Windows and uses flock on POSIX.
    with lock_path(path).open('ab') as handle:
        if os.name != 'nt':
            import fcntl
            fcntl.flock(handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        yield


def wait_for(proc, condition):
    deadline = time.monotonic() + 24
    while time.monotonic() < deadline:
        assert proc.poll() is None, f'Application exited early ({proc.returncode})'
        result = condition()
        if result:
            return result
        time.sleep(.1)
    raise AssertionError('Recovery step timed out')


def test_recovery():
    OUTPUT.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(prefix='recovery-', dir=OUTPUT))
    print('Running', folder, flush=True)
    doc = folder / 'original.xmind'
    original = archive(doc, 'Original')
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_UI_'))}
    for key in ('LOCALAPPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
    steps = ['wait 2600', 'redraw full'] + click('BtnBoard', 'Board1Item0Right', 'BoardClose')
    script.write_text('\n'.join(steps + ['wait 30000', 'quit', '']), encoding='utf-8')
    with subprocess.Popen([str(EXE), str(doc)], cwd=ROOT, env=env) as proc:
        try:
            files = wait_for(proc, lambda: list(folder.rglob('recovery/*.xmind')))
            assert len(files) == 1
            first = files[0]
            directory = first.parent
            assert not list(directory.glob('.zanmind-*.lock')), 'Avoid one persistent save lock per draft'
            assert read_root(first)['children']['attached'][0]['markers'] == [{'markerId': 'task-50'}]
            assert lock_path(first).exists()
            try:
                with hold_lock(first):
                    raise AssertionError('Live draft has no exclusive lock')
            except (PermissionError, BlockingIOError):
                pass
        finally:
            if proc.poll() is None:
                proc.kill()
            proc.wait(timeout=10)
    assert doc.read_bytes() == original

    def run(case, steps, *, check_live=None, close=False, document=None):
        out = folder / case
        out.mkdir()
        end = ['wait 2500', 'log close failed'] if close else []
        script.write_text('\n'.join(['wait 2200', 'redraw full', *steps, *end, 'quit', '']), encoding='utf-8')
        args = [str(EXE)] + ([str(document)] if document else [])
        with desktop_process(args, dict(env, ZAN_UI_OUT=str(out)), out) as proc:
            if check_live:
                wait_for(proc, lambda: (out / 'ready.json').exists())
                check_live()
            proc.wait(timeout=35)
        stderr = (out / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
        log = (out / 'results.log').read_text(encoding='utf-8')
        assert proc.returncode == 0 and not any(s in stderr for s in ('guard (', 'fatal (', 'Unhandled exception')), (stderr, log)
        if close:
            assert 'clickid @DocumentDiscard' in log and 'close failed' not in log and 'COMMAND ERROR' not in log, log
        else:
            assert 'fail=0 command_errors=0' in log, log
        assert doc.read_bytes() == original
        return out

    def draft(stamp):
        return directory / f'{stamp}-{uuid4()}.xmind'

    def unchanged():
        assert set(directory.glob('*.xmind')) == expected.keys()
        for path, content in expected.items():
            assert path.read_bytes() == content, path

    # Two independent crashes, a live instance, an unreadable newer entry, a
    # completed Save As in the recovery folder and an unrelated user file.
    second = draft(9000000000000)
    busy = draft(9500000000000)
    damaged = draft(9600000000000)
    saved = draft(9700000000000)
    unrelated = directory / 'user.xmind'
    damaged.write_bytes(b'corrupt draft')
    save_lock = directory / f'.zanmind-{saved.name}.lock'
    save_lock.write_bytes(b'keep')
    expected = {first: first.read_bytes(), second: archive(second, 'Independent'),
                busy: archive(busy, 'Live', 'task-done'), damaged: damaged.read_bytes(),
                saved: archive(saved, 'Saved document'), unrelated: archive(unrelated, 'User file')}

    def deferred():
        # Check release while the deferring process is still alive.
        assert lock_path(damaged).exists(), 'Corrupt archive was never attempted'
        with hold_lock(first), hold_lock(second), hold_lock(damaged):
            unchanged()

    with hold_lock(busy):
        offer = ['dump tree offer.json']
        advance = click('RecoveryNext') + ['wait 1850', 'redraw full', 'dump tree switched.json']
        out = run('later', offer + advance + advance + click('RecoveryLater') + ['dump tree ready.json', 'wait 1600'],
                  check_live=deferred)
        targets(out, 'offer', 'Recovery', 'RecoveryLater', 'RecoveryRestore', 'RecoveryNext')
        assert not targets(out, 'ready', 'Recovery')
        unchanged()

        # Select the older crash, cancel closing it, then really close via the
        # window guard. UiDriver's quit alone would bypass the guard.
        request_close = ['ev 8 0 0 0 0 0', 'wait 650', 'redraw full']
        out = run('older', advance + click('RecoveryRestore', 'BtnBoard') + ['dump tree restored.json']
                  + click('BoardClose') + request_close + ['dump tree unsaved.json'] + click('DocumentCancel')
                  + request_close + click('DocumentDiscard'), close=True)
        targets(out, 'restored', 'Board', 'Board2Item0Left')
        targets(out, 'unsaved', 'Document', 'DocumentSave', 'DocumentCancel', 'DocumentDiscard')
        del expected[first]
        unchanged()
        assert not lock_path(first).exists()

        # A fresh edit rotates only the restored draft. Leave the new draft
        # behind by exiting via the driver's forced quit.
        out = run('rotate', click('RecoveryRestore', 'BtnBoard') + ['dump tree second.json']
                  + click('Board1Item0Right', 'BoardClose') + ['wait 6200'])
        targets(out, 'second', 'Board', 'Board1Item0Right')
        del expected[second]
        rotated, = set(directory.glob('*.xmind')) - expected.keys()
        assert not lock_path(second).exists() and lock_path(rotated).exists()
        root = read_root(rotated)
        assert root['title'] == 'Independent' and root['children']['attached'][0]['markers'] == [{'markerId': 'task-50'}]
        expected[rotated] = rotated.read_bytes()
        unchanged()

    # A previously occupied entry must be offered once its owner exits.
    out = run('released', click('RecoveryRestore', 'BtnBoard') + ['dump tree live.json']
              + click('BoardClose', 'New', 'DocumentDiscard'))
    targets(out, 'live', 'Board', 'Board3Item0Left')
    del expected[busy]
    unchanged()
    assert not lock_path(busy).exists()

    # Simulate Save As taking over this path while the recovered copy is open.
    # Even identical size and timestamp must not allow deletion of a user save.
    def promote():
        stamp = rotated.stat()
        (directory / f'.zanmind-{rotated.name}.lock').touch()
        rotated.write_bytes(expected[rotated])
        os.utime(rotated, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))

    run('promoted', click('RecoveryRestore') + ['dump tree ready.json', 'wait 1600']
        + click('New', 'DocumentDiscard'), check_live=promote)
    unchanged()

    # A different editor can replace an archive without a ZanMind lock.
    # The new archive is valid, with the same byte length and timestamps.
    replaced = draft(9700000000000)
    expected[replaced] = archive(replaced, 'Before')

    def replace_external():
        stamp = replaced.stat()
        expected[replaced] = archive(replaced, 'Edited')
        assert replaced.stat().st_size == stamp.st_size
        os.utime(replaced, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))

    run('replaced', click('RecoveryRestore') + ['dump tree ready.json', 'wait 1600']
        + click('New', 'DocumentDiscard'), check_live=replace_external)
    unchanged()

    # Two valid, distinct archives with equal byte count, CRC32 and mtime.
    collision = draft(9750000000000)
    previous = archive(collision, 'plumless')
    expected[collision] = previous

    def replace_collision():
        try:
            with hold_lock(collision):
                raise AssertionError('The collision fixture was not the active draft')
        except (PermissionError, BlockingIOError):
            pass
        stamp = collision.stat()
        replacement = archive(collision, 'buckeroo')
        assert replacement != previous and len(previous) == len(replacement)
        assert zlib.crc32(previous) == zlib.crc32(replacement)
        os.utime(collision, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
        assert collision.stat().st_mtime_ns == stamp.st_mtime_ns
        expected[collision] = replacement

    run('collision', click('RecoveryRestore') + ['dump tree ready.json', 'wait 1600']
        + click('New', 'DocumentDiscard'), check_live=replace_collision)
    assert collision.exists(), 'Discard deleted an externally replaced archive with the same CRC32'
    unchanged()

    # A normal save must retire the active draft and its lock, and only those.
    ordinary = folder / 'ordinary.xmind'
    archive(ordinary, 'Normal save')

    def before_save():
        active, = set(directory.glob('*.xmind')) - expected.keys()
        assert read_root(active)['title'] == 'Normal save' and lock_path(active).exists()

    run('save', click('BtnBoard', 'Board1Item0Right', 'BoardClose')
        + ['wait 6200', 'dump tree ready.json', 'wait 1600'] + click('Save') + ['wait 1800'],
        check_live=before_save, document=ordinary)
    assert read_root(ordinary)['children']['attached'][0]['markers'] == [{'markerId': 'task-50'}]
    unchanged()

    broken = draft(9800000000000)
    expected[broken] = archive(broken, 'Cannot serialize', invalid_manifest=True)
    out = run('failed', click('RecoveryRestore', 'BtnBoard', 'Board1Item0Right', 'BoardClose')
              + ['wait 6200', 'redraw full', 'dump tree failed.json'] + click('New')
              + ['dump tree dirty.json'] + click('DocumentCancel'))
    tree = json.loads((out / 'failed.json').read_text(encoding='utf-8'))
    assert any('Could not save recovery draft' in (c.get('text') or '') for c in controls(tree['root']))
    targets(out, 'dirty', 'Document', 'DocumentSave', 'DocumentCancel')
    unchanged()
    assert save_lock.read_bytes() == b'keep'
    assert not list(directory.glob('.zanmind-*.tmp'))
    locks = set(directory.glob('*.xmind.lock'))
    # Save As uses a stable .zanmind-<name>.lock sibling. Only ordinary
    # <draft>.xmind.lock names are ephemeral locks owned by recovery.
    persistent = {save_lock, directory / f'.zanmind-{rotated.name}.lock'}
    assert {p for p in locks if p.name.startswith('.zanmind-')} == persistent
    assert all(p.with_suffix('').exists() for p in locks - persistent)
    print('PASS: independent crash drafts, defer, locks, corrupt entry, discard, rotation and failed autosave')


if __name__ == '__main__':
    test_recovery()

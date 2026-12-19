"""Interrupt Windows writers on local NTFS, using disposable documents only."""
import argparse
from contextlib import contextmanager, nullcontext
import errno
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_late_permissions import windows_acl
from storage_metadata_late import identity, require
from verify_delivery import sha


@contextmanager
def paused(binary, folder, marker):
    with subprocess.Popen([binary], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            deadline = time.monotonic() + 8
            while not (folder / marker).exists():
                if child.poll() is not None:
                    raise RuntimeError((marker, child.returncode, child.communicate()))
                require(time.monotonic() < deadline, 'Missing ' + marker)
                time.sleep(.01)
            stage, = set(folder.glob('.zanmind-*.tmp')) - {folder / '.zanmind-neighbor.tmp'}
            for mode in ('rb', 'r+b'):
                try:
                    with stage.open(mode):
                        raise RuntimeError('Accessible temporary document ' + mode)
                except PermissionError as error:
                    require(error.errno == errno.EACCES, error)
            yield child
        finally:
            if child.poll() is None:
                child.kill()
                child.wait(timeout=5)


def clean(folder):
    neighbor = folder / '.zanmind-neighbor.tmp'
    require(set(folder.glob('.zanmind-*.tmp')) == {neighbor} and neighbor.read_bytes() == b'other',
            'Residual stage or changed neighbor')


def finish(child, folder, expected, marker):
    if expected == 1:
        child.kill()
    else:
        (folder / marker).touch(exist_ok=False)
    out, err = child.communicate(timeout=10)
    require(child.returncode == expected and not err and (expected in (6, 7) or not out),
            (expected, child.returncode, out, err))
    clean(folder)
    return child.returncode


def before_link(binary, create, kind):
    with tempfile.TemporaryDirectory(prefix='protected-save-') as tmp:
        folder = Path(tmp)
        target = folder / ('新建.xmind' if create else 'document.xmind')
        neighbor = folder / '.zanmind-neighbor.tmp'
        neighbor.write_bytes(b'other')
        marker, resume = ('flushed', 'resume') if create else ('staged', 'continue')
        payload = b'edited'
        if create:
            (folder / 'create-fixture').touch()
            payload = bytes(i % 251 for i in range(131073))
            if kind == 'empty':
                (folder / 'empty').touch()
                payload = b''
        else:
            target.write_bytes(b'original')
        expected = {'kill': 1, 'content': 5, 'same-bytes': 5, 'collision': 5, 'conflict': 5,
                    'readonly': 4, 'hardlink': 3, 'stream': 3, 'acl': 6, 'held': 6}.get(kind, 0)
        link = folder / 'another.xmind'
        stream = Path(str(target) + ':ZanMindTest')
        busy = None
        old = None if create else identity(target)
        with paused(binary, folder, marker) as child:
            require((not target.exists()) if create else identity(target) == old, 'Early publication')
            if kind == 'kill':
                competitor = subprocess.run([binary], cwd=folder, capture_output=True, timeout=5)
                busy = competitor.returncode
                require(busy == 6 and not competitor.stderr and
                        (not competitor.stdout if create else '无法取得保存锁'.encode() in competitor.stdout),
                        'Second writer not refused as busy')
            elif kind == 'hardlink':
                os.link(target, link)
            elif kind == 'stream':
                stream.write_bytes(b'retained')
            elif kind == 'readonly':
                target.chmod(stat.S_IREAD)
            elif kind in ('content', 'collision'):
                target.write_bytes(b'external')
            elif kind == 'conflict':
                (folder / 'conflict').touch()
            elif kind == 'same-bytes':
                target.rename(link)
                target.write_bytes(b'original')
                require(identity(target)['inode'] != old['inode'], 'Missing replacement')
            elif kind == 'acl':
                initial = windows_acl(folder, 'read')
                latest = windows_acl(folder, 'protect')
                require(initial != latest, 'DACL did not change')
            before = identity(target) if target.exists() else None
            with target.open('rb') if kind == 'held' else nullcontext():
                code = finish(child, folder, expected, resume)
        retry = None
        if expected:
            require((not target.exists()) if before is None else identity(target) == before,
                    kind + ' changed the target')
            if kind == 'kill':
                require(before == old, 'Contender changed original')
            elif kind == 'hardlink':
                require(link.samefile(target), 'Lost link')
                link.unlink()
            elif kind == 'stream':
                require(stream.read_bytes() == b'retained', 'Lost stream')
                stream.unlink()
            elif kind == 'readonly':
                target.chmod(stat.S_IWRITE)
            elif kind == 'collision':
                target.unlink()
            elif kind == 'conflict':
                (folder / 'conflict').unlink()
            elif kind == 'content':
                target.write_bytes(b'original')
            elif kind == 'same-bytes':
                require(identity(link) == old, 'Lost displaced document')
            elif kind == 'acl':
                require(windows_acl(folder, 'read') == latest, 'Lost changed permissions')
            (folder / marker).unlink()
            (folder / resume).unlink(missing_ok=True)
            with paused(binary, folder, marker) as second:
                retry = finish(second, folder, 0, resume)
        if kind == 'acl':
            require(windows_acl(folder, 'read') == latest, 'Retry changed DACL')
        require(target.read_bytes() == payload and target.stat().st_nlink == 1, 'Bad published bytes or links')
        return dict(operation='create' if create else 'replace', kind=kind, pid=child.pid, exit=code,
                    contender=busy, retry=retry, remaining=0, exclusive=True, sha256=sha(target))


def after_link(binary, create):
    with tempfile.TemporaryDirectory(prefix='after-link-') as tmp:
        folder = Path(tmp)
        (folder / 'link-fixture').touch()
        (folder / '.zanmind-neighbor.tmp').write_bytes(b'other')
        target = folder / '链接.xmind'
        if not create:
            target.write_bytes(b'original')
            (folder / 'replace').touch()
        with paused(binary, folder, 'linked') as child:
            require(target.exists(), 'Missing published name')
            code = finish(child, folder, 1, None)
        require(target.read_bytes() == b'published' and target.stat().st_nlink == 1, 'Lost publication')
        return dict(operation='create' if create else 'replace', kind='linked-kill', pid=child.pid,
                    exit=code, contender=None, retry=None, remaining=0, exclusive=True, sha256=sha(target))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    for key in ('replace', 'create', 'link'):
        parser.add_argument(key, type=Path)
    binaries = {k: v.resolve(strict=True) for k, v in vars(parser.parse_args()).items()}
    hashes = {k: sha(v) for k, v in binaries.items()}
    require(sys.platform == 'win32' and len(set(hashes.values())) == 3, 'Expected three Windows fixtures')
    cases = []
    for create in (False, True):
        kinds = 'empty collision conflict' if create else 'content same-bytes readonly hardlink stream acl held'
        for kind in ['kill'] * 8 + ['commit'] + kinds.split():
            cases.append(before_link(binaries['create' if create else 'replace'], create, kind))
        cases.extend(after_link(binaries['link'], create) for _ in range(4))
    require(hashes == {k: sha(v) for k, v in binaries.items()}, 'Changed binaries')
    print(json.dumps(dict(platform=sys.platform, binaries=hashes, passed=True, cases=cases,
                          power_loss_tested=False, formal_acceptance=False), indent=2))

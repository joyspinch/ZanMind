"""Check a Linux SaveMetadataBarrier writer before it commits an existing file."""
from collections import Counter
import json
import os
from pathlib import Path
import signal
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_metadata_late import identity, require
from storage_sharing import ACL, access_list
from verify_delivery import sha


def observe(child, root):
    deadline = time.monotonic() + 10
    while not (root / 'staged').is_file():
        require(child.poll() is None and time.monotonic() < deadline, 'Missing callback')
        time.sleep(.01)
    candidates = []
    for fd in Path(f'/proc/{child.pid}/fd').iterdir():
        if os.readlink(fd).startswith(str(root) + '/'):
            info = fd.stat()
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 0:
                candidates.append(fd)
    stage, = candidates
    require(stage.read_bytes() == b'edited' and stat.S_IMODE(stage.stat().st_mode) == 0o600
            and not list(root.glob('.zanmind-*.tmp')), 'Expected private, anonymous stage')
    return stage


def exercise(binary, kind):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='replace-') as tmp:
        root = Path(tmp)
        live, moved, other = (root / n for n in ('live', 'moved', 'other'))
        live.mkdir()
        other.mkdir()
        target = live / 'document.xmind'
        target.write_bytes(b'original')
        target.chmod(0o640)
        if kind == 'remove-acl':
            os.setxattr(target, ACL, access_list(65533))
        before = identity(target)
        options = dict(cwd=live, stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        lock = live / '.zanmind-document.xmind.lock'
        with subprocess.Popen([binary], **options) as child:
            try:
                stage = observe(child, live)
                inode = stage.stat().st_ino
                locked = lock.stat().st_ino
                if kind == 'kill':
                    contender = subprocess.run([binary], timeout=6, **options)
                    require(contender.returncode == 6 and '无法取得保存锁'.encode() in contender.stdout
                            and not contender.stderr and identity(target) == before, 'Lost lock')
                    child.kill()
                else:
                    if kind == 'content':
                        target.write_bytes(b'external')
                    elif kind == 'same-bytes':
                        target.rename(live / 'saved')
                        target.write_bytes(b'original')
                    elif kind == 'hardlink':
                        os.link(target, live / 'alias')
                    elif kind == 'xattr':
                        os.setxattr(target, 'user.test', b'keep')
                    elif kind == 'readonly':
                        target.chmod(0o400)
                    elif kind == 'add-acl':
                        os.setxattr(target, ACL, access_list(65533))
                    elif kind == 'remove-acl':
                        os.removexattr(target, ACL)
                    elif kind == 'stage-mode':
                        stage.chmod(0o640)
                    elif kind == 'stage-data':
                        stage.write_bytes(b'EDITED')
                    elif kind == 'stage-attr':
                        os.setxattr(stage, 'user.test', b'changed')
                    if kind == 'parent':
                        live.rename(moved)
                        (other / target.name).write_bytes(b'original')
                        live.symlink_to(other, target_is_directory=True)
                    else:
                        before = identity(target)
                    child_root = moved if kind == 'parent' else live
                    (child_root / 'continue').touch()
                out, err = child.communicate(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
        require(not err and not out, (kind, child.returncode, out, err))
        if kind == 'parent':
            require(target.read_bytes() == b'original' and list(other.iterdir()) == [other / target.name],
                    'Wrote into the replacement directory')
            live.unlink()
            moved.rename(live)
        require(not list(live.glob('.zanmind-*.tmp')) and lock.stat().st_ino == locked, 'Stale stage or lock')
        success = kind in ('commit', 'add-acl', 'remove-acl')
        expected = {'kill': -signal.SIGKILL, 'readonly': 4, 'hardlink': 3, 'xattr': 3}.get(
            kind, 0 if success else 5)
        require(child.returncode == expected, (kind, expected, child.returncode))
        if success:
            require(target.stat().st_ino == inode and target.read_bytes() == b'edited'
                    and target.stat().st_mode == before['mode'], 'Unexpected replacement')
            acl = os.getxattr(target, ACL) if ACL in os.listxattr(target) else None
            require(acl == (access_list(65533) if kind == 'add-acl' else None), 'Incorrect access ACL')
        else:
            require(identity(target) == before, 'Changed original or competing file')
            if kind == 'xattr':
                require(os.getxattr(target, 'user.test') == b'keep', 'Dropped attribute')
                os.removexattr(target, 'user.test')
            elif kind == 'hardlink':
                require((live / 'alias').samefile(target), 'Split linked file')
                (live / 'alias').unlink()
            elif kind == 'content':
                target.write_bytes(b'original')
            elif kind == 'same-bytes':
                require((live / 'saved').read_bytes() == b'original', 'Changed moved file')
            target.chmod(0o640)
            (live / 'staged').unlink()
            (live / 'continue').touch()
            retry = subprocess.run([binary], **options, timeout=10)
            require(retry.returncode == 0 and not retry.stdout and not retry.stderr
                    and target.read_bytes() == b'edited' and stat.S_IMODE(target.stat().st_mode) == 0o640
                    and not list(live.glob('.zanmind-*.tmp')) and lock.stat().st_ino == locked, 'Retry failed')
        return dict(kind=kind, pid=child.pid, exit=child.returncode, inode=inode,
                    remaining=0, retry=None if success else retry.returncode)


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    checksum = sha(program)
    kinds = ['kill'] * 8 + ['commit', 'hardlink', 'xattr', 'readonly', 'content', 'same-bytes',
                            'add-acl', 'remove-acl', 'stage-mode', 'stage-data', 'stage-attr', 'parent']
    rows = [exercise(program, k) for k in kinds]
    require(sha(program) == checksum, 'Binary changed')
    print(json.dumps(dict(platform=sys.platform, sha256=checksum, cases=rows, counts=Counter(kinds),
                          passed=True, power_loss_tested=False, after_link_tested=False), indent=2))

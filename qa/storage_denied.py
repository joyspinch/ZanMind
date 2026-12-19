"""Check Linux replacement failures as an unprivileged user in an isolated directory."""
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_sharing import ACL, access_list


def identity(path):
    info = path.stat()
    acl = os.getxattr(path, ACL) if ACL in os.listxattr(path) else None
    return (info.st_dev, info.st_ino, info.st_uid, info.st_gid, info.st_mode,
            info.st_mtime_ns, acl, path.read_bytes())


def exercise(program, action, scenario, other_group):
    with tempfile.TemporaryDirectory(prefix='zanmind-denied-', dir='/tmp') as folder:
        root = Path(folder)
        source = root / '共享.xmind'
        target = source if action == '--save-worker' else root / '唯一.xmind'
        source.write_bytes(b'[{"id":"s","rootTopic":{"id":"r","title":"original"}}]')
        if source != target:
            target.write_bytes(b'Preserve this separate destination')
        os.setxattr(target, ACL, access_list(65533))
        if scenario == 'other-group':
            os.chown(target, -1, other_group)
        elif scenario == 'owner-denied':
            # A writable ACL mask does not grant the owner permission to write.
            target.chmod(0o460)
        elif scenario == 'executable':
            target.chmod(0o740)
        else:
            raise ValueError(scenario)
        if (not stat.S_ISREG(target.stat().st_mode)
                or os.access(target, os.W_OK) != (scenario != 'owner-denied')):
            raise ValueError('Cannot establish permission precondition')
        (root / 'go').touch()
        before = {path: identity(path) for path in {source, target}}
        result = subprocess.run([program, action, 'edited'], cwd=root, capture_output=True, timeout=15)
        if (result.returncode != 3 or result.stderr
                or result.stdout.decode().strip() != '无法写入或保留文件权限，请另存为'
                or any(identity(path) != expected for path, expected in before.items())
                or list(root.glob('.zanmind-*.tmp'))):
            raise RuntimeError((action, scenario, result.returncode, result.stdout, result.stderr))
        print('PASS', action, scenario, 'original identity, bytes, ACL and unsaved changes retained')


if __name__ == '__main__':
    binary = Path(sys.argv[1]).resolve(strict=True)
    groups = sorted(set(os.getgroups()) - {os.getegid()})
    if not groups or not os.geteuid():
        raise SystemExit('Requires a non-root Linux account with a supplementary group')
    original = hashlib.sha256(binary.read_bytes()).hexdigest()
    print('core', original, 'uid', os.geteuid(), 'gid', os.getegid())
    for operation in ('--save-worker', '--save-as-worker'):
        for case in ('other-group', 'owner-denied', 'executable'):
            exercise(binary, operation, case, groups[0])
    if hashlib.sha256(binary.read_bytes()).hexdigest() != original:
        raise ValueError('Executable changed')

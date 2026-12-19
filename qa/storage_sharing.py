"""Measure preservation of an existing POSIX document's regular sharing modes."""
import hashlib
import json
import os
from pathlib import Path
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile


ACL = 'system.posix_acl_access'


def access_list(uid):
    anonymous = 0xffffffff
    entries = [(1, 6, anonymous), (2, 4, uid), (4, 0, anonymous),
               (16, 4, anonymous), (32, 0, anonymous)]
    return struct.pack('<I', 2) + b''.join(struct.pack('<HHI', *entry) for entry in entries)


def exercise(binary, action, mode, scenario='mode'):
    with tempfile.TemporaryDirectory(prefix='zanmind-sharing-') as tmp:
        root = Path(tmp)
        source = root / '共享.xmind'
        target = source if action == '--save-worker' else root / '唯一.xmind'
        original = b'[{"id":"s","rootTopic":{"id":"r","title":"original"}}]'
        source.write_bytes(original)
        target.write_bytes(original)
        target.chmod(mode)
        if scenario == 'named':
            os.setxattr(target, ACL, access_list(65533))
        elif scenario == 'inherited':
            # The temporary file can inherit entries that the original never had.
            os.setxattr(root, 'system.posix_acl_default', access_list(65532))
        acl = os.getxattr(target, ACL) if ACL in os.listxattr(target) else None
        (root / 'go').touch()
        before = target.stat()
        result = subprocess.run([binary, action, 'edited'], cwd=root, timeout=15, capture_output=True, umask=0o022)
        after = target.stat()
        if result.returncode or any(x in result.stderr for x in (b'guard (', b'fatal (', b'Unhandled exception')):
            raise RuntimeError((result.returncode, result.stdout, result.stderr))
        with zipfile.ZipFile(target) as archive:
            title = json.loads(archive.read('content.json'))[0]['rootTopic']['title']
            if archive.testzip() or title != 'edited' or (source != target and source.read_bytes() != original):
                raise ValueError('Document mismatch')
        if list(root.glob('.zanmind-*.tmp')) or not stat.S_ISREG(after.st_mode):
            raise ValueError('Unexpected file type or stale temporary file')
        current = stat.S_IMODE(after.st_mode)
        same_identity = (before.st_uid, before.st_gid) == (after.st_uid, after.st_gid)
        saved = os.getxattr(target, ACL) if ACL in os.listxattr(target) else None
        ok = current == mode == stat.S_IMODE(before.st_mode) and same_identity and acl == saved
        print('PASS' if ok else 'FAIL', action, scenario, f'{mode:04o} -> {current:04o}',
              'same_owner_group', same_identity, 'same_acl', acl == saved)
        return ok


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    initial = hashlib.sha256(program.read_bytes()).hexdigest()
    print('core', initial)
    results = [exercise(program, action, mode) for action in ('--save-worker', '--save-as-worker')
               for mode in (0o600, 0o640, 0o660, 0o644)]
    results.extend(exercise(program, action, 0o640, scenario) for action in ('--save-worker', '--save-as-worker')
                   for scenario in ('named', 'inherited'))
    sys.exit(int(not all(results) or hashlib.sha256(program.read_bytes()).hexdigest() != initial))

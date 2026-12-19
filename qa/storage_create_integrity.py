"""Check the unpublished inode of our Linux test child during its version callback."""
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_create_interruption import staged_file
from storage_metadata_late import require
from verify_delivery import sha


def exercise(program, kind):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='create-integrity-') as tmp:
        root = Path(tmp)
        (root / 'create-fixture').touch()
        target = root / '新建.xmind'
        data = bytes(i % 251 for i in range(131073))
        options = dict(cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        with subprocess.Popen([program], **options) as child:
            try:
                path, info = staged_file(root, child, data)
                require(info.st_nlink == 0 and not os.path.lexists(target), 'Expected anonymous creation')
                with path.open('r+b', buffering=0) as handle:
                    fd = handle.fileno()
                    require(os.path.samestat(info, os.fstat(fd)), 'Stage changed')
                    if kind == 'mode':
                        os.fchmod(fd, 0o400)
                        require(stat.S_IMODE(os.fstat(fd).st_mode) == 0o400, 'Mode unchanged')
                    elif kind == 'attribute':
                        os.setxattr(fd, 'user.zanmind.fixture', b'changed')
                        require(os.getxattr(fd, 'user.zanmind.fixture') == b'changed', 'Attribute missing')
                    elif kind == 'truncate':
                        handle.truncate(65536)
                        require(os.fstat(fd).st_size == 65536, 'Truncation failed')
                    else:
                        offset = len(data) if kind == 'append' else int(kind)
                        marker = b'\xff'
                        require(os.pwrite(fd, marker, offset) == 1 and os.pread(fd, 1, offset) == marker,
                                'Marker missing')
                    os.fsync(fd)
                (root / 'resume').touch()
                out, err = child.communicate(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
        require(child.returncode in (5, 7) and not err and not os.path.lexists(target)
                and not list(root.glob('.zanmind-*.tmp')), (kind, child.returncode, out, err))
        (root / 'flushed').unlink()
        retry = subprocess.run([program], **options, timeout=10)
        require(retry.returncode == 0 and not retry.stderr and not retry.stdout
                and target.read_bytes() == data and target.stat().st_nlink == 1
                and stat.S_IMODE(target.stat().st_mode) == 0o600 and not os.listxattr(target)
                and not list(root.glob('.zanmind-*.tmp')), 'Invalid retry')
        return dict(kind=kind, exit=child.returncode, diagnostic=out.decode().strip(),
                    retry=retry.returncode, content=sha(target))


if __name__ == '__main__':
    binary = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(binary)
    cases = [exercise(binary, kind) for kind in
             ('0', '65535', '65536', '131072', 'append', 'truncate', 'mode', 'attribute')]
    require(sha(binary) == expected, 'Changed program')
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=True, cases=cases), indent=2))

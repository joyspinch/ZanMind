"""Inject partial writes and low space before a new file can be published on Linux."""
import json
import os
from pathlib import Path
import resource
import signal
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_metadata_late import require
from verify_delivery import sha


def limit_write():
    signal.signal(signal.SIGXFSZ, signal.SIG_IGN)
    resource.setrlimit(resource.RLIMIT_FSIZE, (65536, 65536))


def exercise(binary, kind):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='create-space-') as tmp:
        root = Path(tmp)
        mounted = kind != 'short'
        if mounted:
            subprocess.run(['mount', '-t', 'tmpfs', '-o', 'size=1M,nodev,nosuid', 'tmpfs', tmp], check=True)
        try:
            if mounted:
                info = os.statvfs(root)
                require(root.is_mount() and info.f_blocks * info.f_frsize <= 1048576, 'Not a limited tmpfs')
            (root / 'create-fixture').touch()
            (root / 'resume').touch()
            neighbor = root / '.zanmind-not-ours.tmp'
            neighbor.write_bytes(b'preserve')
            stamp = neighbor.stat()
            if mounted:
                info = os.statvfs(root)
                blocks = 0 if kind == 'full' else 1
                (root / 'filler').write_bytes(bytes((info.f_bavail - blocks) * info.f_frsize))
                require(os.statvfs(root).f_bavail == blocks, 'Fixture has unexpected free space')
            before = {p.name for p in root.iterdir()}
            available = os.statvfs(root).f_bavail
            failed = subprocess.run([binary], cwd=root, capture_output=True, timeout=10,
                                    preexec_fn=None if mounted else limit_write)
            require(failed.returncode == 7 and not failed.stderr
                    and failed.stdout.strip() == b'Cannot write or flush anonymous file stage',
                    (kind, failed.returncode, failed.stdout, failed.stderr))
            require({p.name for p in root.iterdir()} == before and neighbor.read_bytes() == b'preserve'
                    and neighbor.stat().st_ino == stamp.st_ino, 'Unexpected side effects on write failure')
            if mounted:
                require(os.statvfs(root).f_bavail == available, 'Space held after closing the unnamed inode')
                (root / 'filler').unlink()
            retry = subprocess.run([binary], cwd=root, capture_output=True, timeout=10)
            target = root / '新建.xmind'
            require(retry.returncode == 0 and not retry.stderr and not retry.stdout
                    and target.read_bytes() == bytes(i % 251 for i in range(131073))
                    and target.stat().st_nlink == 1 and target.stat().st_mode & 0o777 == 0o600
                    and list(root.glob('.zanmind-*.tmp')) == [neighbor]
                    and neighbor.read_bytes() == b'preserve' and neighbor.stat().st_ino == stamp.st_ino,
                    'Retry changed another file or published invalid data')
            return dict(kind=kind, exit=failed.returncode, retry=retry.returncode, content=sha(target),
                        other_unchanged=True, free_blocks=available if mounted else None)
        finally:
            if mounted:
                subprocess.run(['umount', tmp], check=True)


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(program)
    cases = [exercise(program, kind) for kind in ('short', 'full', 'one-block')]
    require(sha(program) == expected, 'Changed program')
    print(json.dumps(dict(platform=sys.platform, sha256=expected, cases=cases, passed=True), indent=2))

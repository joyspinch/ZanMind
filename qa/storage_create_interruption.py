"""Linux only. Exercise exclusive creation with synthetic data under /tmp."""
import hashlib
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
from storage_metadata_late import require
from verify_delivery import sha


def staged_file(root, child, data):
    deadline = time.monotonic() + 10
    while not (root / 'flushed').exists():
        require(child.poll() is None and time.monotonic() < deadline, 'No version callback')
        time.sleep(.01)
    require((root / '.zanmind-新建.xmind.lock').is_file(), 'No save lock')
    names = list(root.glob('.zanmind-*.tmp'))
    if names:
        path, = names
    else:
        # Observe only our child's unnamed inode in this fixture. Never
        # infer a successful anonymous write from a missing temporary name.
        matches = []
        for fd in Path(f'/proc/{child.pid}/fd').iterdir():
            if not os.readlink(fd).startswith(str(root) + '/'):
                continue
            info = fd.stat()
            if stat.S_ISREG(info.st_mode) and info.st_nlink == 0:
                matches.append(fd)
        path, = matches
    info = path.stat()
    require(info.st_nlink == len(names) and stat.S_IMODE(info.st_mode) == 0o600
            and path.read_bytes() == data, 'Invalid staged bytes or access')
    return path, info


def exercise(program, kind):
    with tempfile.TemporaryDirectory(dir='/tmp', prefix='create-interrupt-') as tmp:
        root = Path(tmp)
        target = root / '新建.xmind'
        (root / 'create-fixture').touch()
        if kind == 'empty':
            (root / 'empty').touch()
        data = b'' if kind == 'empty' else bytes(i % 251 for i in range(131073))
        options = dict(cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        with subprocess.Popen([program], **options) as child:
            try:
                stage, info = staged_file(root, child, data)
                require(not target.exists(), 'Published before approval')
                if kind == 'kill':
                    contender = subprocess.run([program], timeout=6, **options)
                    require(contender.returncode == 6 and not contender.stdout and not contender.stderr
                            and stage.read_bytes() == data, 'Contender did not preserve the first writer')
                    child.kill()
                else:
                    if kind == 'conflict':
                        (root / 'conflict').touch()
                    if kind == 'occupied':
                        target.write_bytes(b'external')
                        occupied = target.stat().st_ino
                    if kind == 'link':
                        target.symlink_to('missing')
                    (root / 'resume').touch()
                out, err = child.communicate(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
        code = child.returncode
        require(not err, err)
        if kind in ('create', 'empty'):
            require(code == 0 and not out and target.stat().st_ino == info.st_ino
                    and stat.S_IMODE(target.stat().st_mode) == 0o600 and target.stat().st_nlink == 1
                    and target.read_bytes() == data, 'Wrong published content, mode or inode')
        elif kind == 'occupied':
            require(code == 7 and target.stat().st_ino == occupied and target.read_bytes() == b'external',
                    'Existing file overwritten')
        elif kind == 'link':
            require(code in (5, 7) and target.is_symlink() and os.readlink(target) == 'missing'
                    and not target.exists(), 'Dangling link replaced')
        else:
            require(code == (-signal.SIGKILL if kind == 'kill' else 5)
                    and not out and not os.path.lexists(target), 'Unexpected approval')
        residuals = list(root.glob('.zanmind-*.tmp'))
        require(all(p.stat().st_ino == info.st_ino and p.read_bytes() == data for p in residuals),
                'Unknown leftover')
        retry = None
        if kind == 'kill':
            (root / 'flushed').unlink()
            (root / 'resume').touch()
            repeated = subprocess.run([program], timeout=10, **options)
            require(repeated.returncode == 0 and not repeated.stdout and not repeated.stderr
                    and target.read_bytes() == data and list(root.glob('.zanmind-*.tmp')) == residuals,
                    'Failed to recover the creation lock or disturbed another file')
            retry = repeated.returncode
        return dict(kind=kind, exit=code, pid=child.pid, size=len(data), sha256=hashlib.sha256(data).hexdigest(),
                    links_at_flush=info.st_nlink, remaining=len(residuals), retry=retry)


if __name__ == '__main__':
    binary = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(binary)
    cases = [exercise(binary, kind) for kind in ('kill', 'create', 'empty', 'conflict', 'occupied', 'link')
             for _ in range(4)]
    require(sha(binary) == expected, 'Changed program')
    passed = all(not item['links_at_flush'] and not item['remaining'] for item in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=passed, cases=cases,
                          power_loss_tested=False), indent=2))
    sys.exit(int(not passed))

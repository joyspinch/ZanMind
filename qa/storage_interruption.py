"""Stop a disposable atomic writer after flush while it owns the document lock."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_metadata_late import identity, require
from verify_delivery import sha


def wait_staged(child, folder, previous):
    deadline = time.monotonic() + 8
    while not (folder / 'staged').is_file():
        require(child.poll() is None and time.monotonic() < deadline, 'Writer did not acquire the lock')
        time.sleep(.01)
    staged, = set(folder.glob('.zanmind-*.tmp')) - previous
    require(staged.read_bytes() == b'edited', 'Partial staging file')
    if os.name != 'nt':
        require(stat.S_IMODE(staged.stat().st_mode) == 0o600, 'Unexpected staging permissions')
    return staged


def exercise(binary):
    with tempfile.TemporaryDirectory(prefix='save-stop-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        if os.name != 'nt':
            target.chmod(0o600)
        before = identity(target)
        options = dict(cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with subprocess.Popen([binary], **options) as owner:
            try:
                staged = wait_staged(owner, folder, set())
                flushed = identity(staged)
                lock = folder / '.zanmind-document.xmind.lock'
                lock_inode = lock.stat().st_ino
                contender = subprocess.run([binary], timeout=6, **options)
                require(contender.returncode == 6 and not contender.stderr
                        and '无法取得保存锁'.encode() in contender.stdout, 'Second writer not refused as busy')
                require(owner.poll() is None and identity(target) == before and identity(staged) == flushed
                        and set(folder.glob('.zanmind-*.tmp')) == {staged}, 'Second writer changed files')
                owner.kill()
                stdout, stderr = owner.communicate(timeout=5)
                require(owner.returncode != 0 and not stdout and not stderr, 'Expected forced termination')
            finally:
                if owner.poll() is None:
                    owner.kill()
        require(identity(target) == before and identity(staged) == flushed, 'Original or staged file changed')
        (folder / 'staged').unlink()
        with subprocess.Popen([binary], **options) as retry:
            try:
                new = wait_staged(retry, folder, {staged})
                require(lock.stat().st_ino == lock_inode and identity(target) == before, 'Lock or document changed')
                (folder / 'continue').touch(exist_ok=False)
                stdout, stderr = retry.communicate(timeout=10)
                require(retry.returncode == 0 and not stdout and not stderr and not new.exists()
                        and target.read_bytes() == b'edited', 'Retry failed')
            finally:
                if retry.poll() is None:
                    retry.kill()
        require(set(folder.glob('.zanmind-*.tmp')) == {staged} and identity(staged) == flushed,
                'Unexpected staging cleanup')
        return dict(owner=owner.pid, forced_exit=owner.returncode, contender=contender.returncode,
                    retry=retry.returncode, before=before, after=identity(target), residual_stage=flushed)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    parser.add_argument('--rounds', type=int, choices=range(1, 33), default=8)
    args = parser.parse_args()
    binary = args.binary.resolve(strict=True)
    expected = sha(binary)
    cases = [exercise(binary) for _ in range(args.rounds)]
    require(sha(binary) == expected, 'Changed binary')
    print(json.dumps(dict(platform=sys.platform, sha256=expected, cases=cases,
                          power_loss_tested=False, formal_acceptance=False), indent=2))

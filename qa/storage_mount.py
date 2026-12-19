"""Verify rejection on a Linux mount which ignores private file creation."""
import argparse
import hashlib
import os
from pathlib import Path
import stat
import subprocess
import tempfile


def verify(binary, parent):
    sha = hashlib.sha256(binary.read_bytes()).hexdigest()
    print('core', sha)
    with tempfile.TemporaryDirectory(prefix='zanmind-mode-', dir=parent) as folder:
        root = Path(folder)
        probe = root / 'private'
        os.close(os.open(probe, os.O_EXCL | os.O_CREAT | os.O_WRONLY, 0o600))
        mode = stat.S_IMODE(probe.stat().st_mode)
        if not mode & 0o077:
            raise ValueError('This filesystem did not reproduce ignored group or world restrictions')
        print('private probe', oct(mode))
        source = root / '共享.xmind'
        data = b'[{"id":"s","rootTopic":{"id":"r","title":"old"}}]'
        source.write_bytes(data)
        (root / 'go').touch()
        for action in ('--save-worker', '--save-as-worker', '--create-worker'):
            run = subprocess.run([binary, action, 'edited'], cwd=root, capture_output=True, timeout=15)
            if (run.returncode != 3 or source.read_bytes() != data or (root / '唯一.xmind').exists()
                    or list(root.glob('.zanmind-*.tmp')) or run.stderr
                    or run.stdout.decode().strip() != '无法写入或保留文件权限，请另存为'):
                raise RuntimeError((action, run.returncode, run.stdout, run.stderr))
            print('PASS', action, 'original preserved, dirty state retained, no published copy or temporary file')
    if hashlib.sha256(binary.read_bytes()).hexdigest() != sha:
        raise ValueError('Executable changed')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('exe', type=Path)
    parser.add_argument('--parent', type=Path, required=True)
    args = parser.parse_args()
    verify(args.exe.resolve(strict=True), args.parent.resolve(strict=True))

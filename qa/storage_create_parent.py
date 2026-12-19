"""Move a disposable save directory while the create callback owns its lock."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_create_interruption import staged_file
from storage_metadata_late import require
from verify_delivery import sha


def exercise(program, mode):
    with tempfile.TemporaryDirectory(prefix='create-parent-', dir='/tmp') as local:
        root = Path(local)
        live, moved, other = (root / name for name in ('live', 'moved', 'other'))
        live.mkdir()
        other.mkdir()
        (live / 'create-fixture').touch()
        data = bytes(i % 251 for i in range(131073))
        options = dict(stdout=subprocess.PIPE, stderr=subprocess.PIPE, umask=0o022)
        with subprocess.Popen([program], cwd=live, **options) as child:
            try:
                _, info = staged_file(live, child, data)
                require(info.st_nlink == 0, 'Requires the anonymous creation path')
                live.rename(moved)
                if mode == 'directory':
                    live.mkdir()
                elif mode == 'symlink':
                    live.symlink_to(other.name, target_is_directory=True)
                before = moved.stat().st_ino
                require(not live.exists() or live.stat().st_ino != before, 'Failed to switch directories')
                (moved / 'resume').touch()
                out, err = child.communicate(timeout=10)
            finally:
                if child.poll() is None:
                    child.kill()
        require(not err, err)
        destinations = [path for path in (live, moved) if os.path.lexists(path / '新建.xmind')]
        result = dict(mode=mode, exit=child.returncode, diagnostic=out.decode().strip(),
                      published=[path.name for path in destinations], retry=None)
        if child.returncode in (5, 7) and not destinations:
            if mode == 'directory':
                live.rmdir()
            elif mode == 'symlink':
                live.unlink()
            moved.rename(live)
            (live / 'flushed').unlink()
            retry = subprocess.run([program], cwd=live, timeout=10, **options)
            require(retry.returncode == 0 and not retry.stdout and not retry.stderr
                    and (live / '新建.xmind').read_bytes() == data and not list(other.iterdir())
                    and not list(live.glob('.zanmind-*.tmp')), 'Parent recovery failed')
            result['retry'] = retry.returncode
        return result


if __name__ == '__main__':
    binary = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(binary)
    cases = [exercise(binary, kind) for kind in ('directory', 'symlink', 'absent') for _ in range(4)]
    require(sha(binary) == expected, 'Changed program')
    passed = all(row['retry'] == 0 for row in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, cases=cases, passed=passed), indent=2))
    sys.exit(int(not passed))

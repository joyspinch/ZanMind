"""Modify only temporary documents, after staging and before the last save checks."""
import hashlib
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile
import time


def require(condition, message):
    if not condition:
        raise RuntimeError(message)


def identity(path):
    info = path.stat()
    return dict(inode=info.st_ino, links=info.st_nlink, mode=info.st_mode,
                flags=getattr(info, 'st_file_attributes', None), mtime=info.st_mtime_ns,
                sha256=hashlib.sha256(path.read_bytes()).hexdigest())


def execute(binary, folder, change):
    with subprocess.Popen([binary], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
        try:
            deadline = time.monotonic() + 8
            while not (folder / 'staged').is_file():
                require(child.poll() is None and time.monotonic() < deadline, 'Did not reach the version check')
                time.sleep(.01)
            staged, = folder.glob('.zanmind-*.tmp')
            require(staged.read_bytes() == b'edited' and (folder / '.zanmind-document.xmind.lock').is_file(),
                    'Expected the flushed temporary and save lock')
            change()
            (folder / 'continue').touch(exist_ok=False)
            out, err = child.communicate(timeout=10)
            require(not out and not err, (out, err))
        finally:
            if child.poll() is None:
                child.kill()
                child.wait()
    require(not list(folder.glob('.zanmind-*.tmp')), 'Staging file left behind')
    for name in ('staged', 'continue'):
        (folder / name).unlink()
    return child.returncode


def exercise(binary, kind):
    with tempfile.TemporaryDirectory(prefix='late-metadata-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        link = folder / 'shared.xmind'
        stream = Path(str(target) + ':ZanMindTest')
        payload = b'\x00\xffretained\x00'
        original = identity(target)
        changed = {}

        def update():
            require(identity(target) == original, 'Original modified before publication')
            if kind == 'hardlink':
                os.link(target, link)
            elif kind == 'stream':
                stream.write_bytes(payload)
            elif kind == 'xattr':
                os.setxattr(target, 'user.zanmind-test', payload)
            elif kind == 'readonly':
                target.chmod(stat.S_IREAD)
            elif kind == 'contents':
                target.write_bytes(b'external')
            else:
                raise ValueError(kind)
            changed.update(identity(target))

        code = execute(binary, folder, update)
        require(code == {'readonly': 4, 'contents': 5}.get(kind, 3), f'{kind} unexpected exit {code}')
        require(changed == identity(target), f'{kind} target changed')
        if kind == 'hardlink':
            require(link.samefile(target) and changed['links'] == 2, 'Link split')
            link.unlink()
        elif kind == 'stream':
            require(stream.read_bytes() == payload, 'Stream lost')
            stream.unlink()
        elif kind == 'xattr':
            require(os.getxattr(target, 'user.zanmind-test') == payload, 'Attribute lost')
            os.removexattr(target, 'user.zanmind-test')
        elif kind == 'readonly':
            target.chmod(original['mode'])
        elif kind == 'contents':
            require(target.read_bytes() == b'external', 'External edit lost')
            target.write_bytes(b'original')
        require(target.read_bytes() == b'original', 'Unexpected retry input')
        retry = execute(binary, folder, lambda: None)
        require(retry == 0 and target.read_bytes() == b'edited', 'Retry failed')
        return dict(kind=kind, before=original, protected=changed, refused=code, retry=retry)


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    checksum = hashlib.sha256(program.read_bytes()).hexdigest()
    cases = [exercise(program, k) for k in ('hardlink', 'stream' if os.name == 'nt' else 'xattr',
                                            'readonly', 'contents')]
    require(hashlib.sha256(program.read_bytes()).hexdigest() == checksum, 'Program changed')
    print(json.dumps(dict(platform=sys.platform, sha256=checksum, cases=cases), indent=2))

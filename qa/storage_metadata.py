"""Verify safe refusal before replacing multiply linked or annotated documents."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


def identity(path):
    info = path.stat()
    return (info.st_dev, info.st_ino, info.st_nlink, info.st_mode, info.st_mtime_ns, path.read_bytes())


def exercise(binary, action, scenario):
    with tempfile.TemporaryDirectory(prefix='zanmind-meta-') as tmp:
        root = Path(tmp)
        source = root / '共享.xmind'
        target = source if action == '--save-worker' else root / '唯一.xmind'
        original = b'[{"id":"s","rootTopic":{"id":"r","title":"original"}}]'
        source.write_bytes(original)
        if target != source:
            target.write_bytes(original.replace(b'original', b'different'))
        alias = root / 'second-name.xmind'
        extra = b'\x00\xffdocument metadata\x00'
        if scenario == 'hardlink':
            os.link(target, alias)
            if target.stat().st_nlink != 2 or not alias.samefile(target):
                raise RuntimeError('Missing second link')
        elif os.name == 'nt':
            stream = Path(str(target) + ':ZanMindTest')
            stream.write_bytes(extra)
            if stream.read_bytes() != extra:
                raise RuntimeError('Missing alternate data stream')
        else:
            os.setxattr(target, 'user.zanmind-test', extra)
            if os.getxattr(target, 'user.zanmind-test') != extra:
                raise RuntimeError('Missing extended attribute')
        before = {path: identity(path) for path in {source, target}}
        (root / 'go').touch()

        def run():
            proc = subprocess.run([binary, action, 'edited'], cwd=root, timeout=15, capture_output=True)
            if proc.stderr or list(root.glob('.zanmind-*.tmp')):
                raise RuntimeError((proc.stderr, 'Unexpected diagnostic or staging file'))
            return proc.returncode, proc.stdout

        code, message = run()
        if scenario == 'hardlink':
            retained = target.samefile(alias) and alias.read_bytes() == before[target][-1]
        elif os.name == 'nt':
            retained = stream.exists() and stream.read_bytes() == extra
        else:
            retained = ('user.zanmind-test' in os.listxattr(target)
                        and os.getxattr(target, 'user.zanmind-test') == extra)
        unchanged = all(identity(path) == record for path, record in before.items())
        ok = code == 3 and retained and unchanged and bool(message.strip())
        if ok:
            if scenario == 'hardlink':
                alias.unlink()
            elif os.name == 'nt':
                stream.unlink()
            else:
                os.removexattr(target, 'user.zanmind-test')
            retry, _ = run()
            ok = retry == 0 and (source == target or identity(source) == before[source])
            if ok:
                with zipfile.ZipFile(target) as archive:
                    ok = (archive.testzip() is None and
                          json.loads(archive.read('content.json'))[0]['rootTopic']['title'] == 'edited')
        print('PASS' if ok else 'FAIL', action, scenario, 'exit', code, 'retained', retained,
              'unchanged', unchanged, 'retry_verified', ok, flush=True)
        return ok


if __name__ == '__main__':
    exe = Path(sys.argv[1]).resolve(strict=True)
    digest = hashlib.sha256(exe.read_bytes()).hexdigest()
    print(sys.platform, digest, flush=True)
    outcomes = [exercise(exe, op, case) for op in ('--save-worker', '--save-as-worker')
                for case in ('hardlink', 'stream' if os.name == 'nt' else 'xattr')]
    sys.exit(int(not all(outcomes) or hashlib.sha256(exe.read_bytes()).hexdigest() != digest))

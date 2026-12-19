"""Add metadata or a linked name without replacing the staged file."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_interruption import wait_staged
from storage_metadata_late import identity, require
from verify_delivery import sha


def exercise(binary, kind, conflict):
    with tempfile.TemporaryDirectory(prefix='stage-attachment-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        link = folder / 'second-name'
        payload = b'external changes'
        options = dict(cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)

        def attached():
            if not stage.is_file():
                return False
            if kind == 'hardlink':
                return link.samefile(stage)
            if kind == 'stream':
                return Path(str(stage) + ':External').read_bytes() == payload
            return os.getxattr(stage, 'user.external') == payload

        with subprocess.Popen([binary], **options) as writer:
            try:
                stage = wait_staged(writer, folder, set())
                original = identity(stage)
                if kind == 'hardlink':
                    os.link(stage, link)
                elif kind == 'stream':
                    Path(str(stage) + ':External').write_bytes(payload)
                else:
                    os.setxattr(stage, 'user.external', payload)
                current = identity(stage)
                require(attached() and original['inode'] == current['inode']
                        and original['sha256'] == current['sha256'], 'Invalid attachment fixture')
                if conflict:
                    target.write_bytes(b'external edit')
                before = identity(target)
                (folder / 'continue').touch(exist_ok=False)
                out, err = writer.communicate(timeout=10)
                require(not out and not err, (out, err))
            finally:
                if writer.poll() is None:
                    writer.kill()
        result = dict(kind=kind, conflict=conflict, exit=writer.returncode, before=before, after=identity(target),
                      staged=current, retained=attached() and identity(stage) == current, retry=None)
        if writer.returncode == 5 and result['retained'] and result['after'] == before:
            if conflict:
                target.write_bytes(b'original')
            (folder / 'staged').unlink()
            retry = subprocess.run([binary], timeout=10, **options)
            require(retry.returncode == 0 and not retry.stdout and not retry.stderr and attached()
                    and identity(stage) == current and target.read_bytes() == b'edited'
                    and set(folder.glob('.zanmind-*.tmp')) == {stage}, 'Unexpected retry result')
            result['retry'] = retry.returncode
        return result


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(program)
    cases = [exercise(program, kind, conflict) for kind in ('hardlink', 'stream' if os.name == 'nt' else 'xattr')
             for conflict in (False, True)]
    require(sha(program) == expected, 'Changed program')
    passed = all(case['retry'] == 0 for case in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=passed, cases=cases), indent=2))
    sys.exit(int(not passed))

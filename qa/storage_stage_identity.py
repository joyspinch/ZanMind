"""Swap a flushed sibling for a byte-identical file in an isolated save fixture."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_interruption import wait_staged
from storage_metadata_late import identity, require
from storage_stage_integrity import replace_stage
from verify_delivery import sha


def exercise(binary, conflict, metadata):
    with tempfile.TemporaryDirectory(prefix='stage-identity-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        options = dict(cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with subprocess.Popen([binary], **options) as writer:
            try:
                stage = wait_staged(writer, folder, set())
                stamp = stage.stat()
                replacement = folder / 'external'
                replacement.write_bytes(stage.read_bytes())
                if os.name != 'nt':
                    replacement.chmod(stat.S_IMODE(stamp.st_mode))
                if metadata:
                    if os.name == 'nt':
                        Path(str(replacement) + ':External').write_bytes(b'retain')
                    else:
                        os.setxattr(replacement, 'user.external', b'retain')
                os.utime(replacement, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                expected = identity(replacement)
                require(expected['inode'] != stamp.st_ino and expected['mtime'] == stamp.st_mtime_ns
                        and expected['sha256'] == sha(stage), 'Wrong replacement fixture')
                operation = replace_stage(replacement, stage)
                require(identity(stage) == expected, 'Substitution did not complete')
                if conflict:
                    target.write_bytes(b'external edit')
                before = identity(target)
                (folder / 'continue').touch(exist_ok=False)
                out, err = writer.communicate(timeout=10)
                require(not out and not err, (out, err))
            finally:
                if writer.poll() is None:
                    writer.kill()

        def retained():
            if not stage.is_file() or identity(stage) != expected:
                return False
            if not metadata:
                return True
            if os.name == 'nt':
                return Path(str(stage) + ':External').read_bytes() == b'retain'
            return os.getxattr(stage, 'user.external') == b'retain'

        result = dict(conflict=conflict, metadata=metadata, operation=operation, original_inode=stamp.st_ino,
                      external=expected, exit=writer.returncode, before=before, after=identity(target),
                      retained=retained(), retry=None)
        if writer.returncode == 5 and result['retained'] and before == result['after']:
            if conflict:
                target.write_bytes(b'original')
            (folder / 'staged').unlink()
            retry = subprocess.run([binary], timeout=10, **options)
            require(retry.returncode == 0 and not retry.stdout and not retry.stderr
                    and target.read_bytes() == b'edited' and retained()
                    and set(folder.glob('.zanmind-*.tmp')) == {stage}, 'Retry lost the replacement')
            result['retry'] = retry.returncode
        return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    program = parser.parse_args().binary.resolve(strict=True)
    expected = sha(program)
    cases = [exercise(program, conflict, metadata) for conflict in (False, True) for metadata in (False, True)]
    require(sha(program) == expected, 'Changed binary')
    passed = all(case['retry'] == 0 for case in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=passed, cases=cases), indent=2))
    sys.exit(int(not passed))

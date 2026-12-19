"""Exercise interruption and concurrent edits to disposable staging files only."""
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
from verify_delivery import sha


def replace_stage(replacement, stage):
    try:
        replacement.replace(stage)
        return 'replace'
    except PermissionError as exc:
        if os.name != 'nt' or exc.winerror != 5:
            raise
    # Windows can reject replacement of an open file while still allowing
    # both renames. Require a real substitution before resuming the writer.
    displaced = stage.with_suffix('.displaced')
    original = identity(stage)
    stage.rename(displaced)
    replacement.rename(stage)
    require(identity(displaced) == original, 'Displaced sibling changed')
    return 'rename-pair'


def exercise(binary, kind):
    with tempfile.TemporaryDirectory(prefix='stage-integrity-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        before = identity(target)
        options = dict(cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with subprocess.Popen([binary], **options) as writer:
            try:
                stage = wait_staged(writer, folder, set())
                stamp = stage.stat()
                if kind == 'truncate':
                    stage.write_bytes(b'ed')
                elif kind == 'replace':
                    replacement = folder / 'other'
                    replacement.write_bytes(b'custom')
                    if os.name != 'nt':
                        replacement.chmod(stat.S_IMODE(stamp.st_mode))
                    replace_stage(replacement, stage)
                elif kind == 'same-size':
                    stage.write_bytes(b'change')
                elif kind == 'append':
                    with stage.open('ab') as stream:
                        stream.write(b'!')
                elif kind == 'both':
                    stage.write_bytes(b'change')
                    target.write_bytes(b'external')
                    before = identity(target)
                else:
                    raise ValueError(kind)
                os.utime(stage, ns=(stamp.st_atime_ns, stamp.st_mtime_ns))
                changed = identity(stage)
                require(changed['mtime'] == stamp.st_mtime_ns, 'Cannot restore test modification time')
                (folder / 'continue').touch(exist_ok=False)
                out, err = writer.communicate(timeout=10)
                require(not out and not err, (out, err))
            finally:
                if writer.poll() is None:
                    writer.kill()
        original_intact = identity(target) == before
        external_intact = stage.is_file() and identity(stage) == changed
        record = dict(kind=kind, exit=writer.returncode, original_intact=original_intact,
                      external_intact=external_intact, before=before, after=identity(target),
                      staged=changed, retry=None)
        if writer.returncode != 5 or not original_intact or not external_intact:
            return record
        if kind == 'both':
            target.write_bytes(b'original')
        (folder / 'staged').unlink()
        retry = subprocess.run([binary], timeout=10, **options)
        require(retry.returncode == 0 and not retry.stdout and not retry.stderr
                and target.read_bytes() == b'edited' and identity(stage) == changed
                and set(folder.glob('.zanmind-*.tmp')) == {stage}, 'Retry lost the other file')
        record['retry'] = retry.returncode
        return record


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    args = parser.parse_args()
    program = args.binary.resolve(strict=True)
    expected = sha(program)
    cases = [exercise(program, k) for k in ('truncate', 'same-size', 'append', 'replace', 'both')]
    require(sha(program) == expected, 'Changed program')
    passed = all(c['retry'] == 0 for c in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=passed, cases=cases), indent=2))
    sys.exit(int(not passed))

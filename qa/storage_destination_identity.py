"""Replace a document with an identical file while the named save is paused."""
import json
import os
from pathlib import Path
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_metadata_late import execute, identity, require
from storage_stage_integrity import replace_stage
from verify_delivery import sha


def exercise(binary, operation):
    with tempfile.TemporaryDirectory(prefix='save-destination-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        moved = folder / 'prior.xmind'
        alternative = folder / 'alternative.xmind'
        if operation != 'appeared':
            target.write_bytes(b'original')
        alternative.write_bytes(b'original')
        initial = identity(target) if target.exists() else None
        protected = {}
        actions = []

        def exchange():
            require((identity(target) if target.exists() else None) == initial, 'Early modification')
            if operation == 'rename':
                target.rename(moved)
                alternative.rename(target)
                actions.append('rename-pair')
            elif operation == 'replace':
                actions.append(replace_stage(alternative, target))
            elif operation == 'appeared':
                alternative.rename(target)
                actions.append('create')
            else:
                raise ValueError(operation)
            if initial:
                os.utime(target, ns=(target.stat().st_atime_ns, initial['mtime']))
            protected.update(identity(target))
            if initial:
                require(protected['inode'] != initial['inode'] and
                        all(protected[key] == initial[key] for key in ('sha256', 'mode', 'mtime', 'links')),
                        'Expected identical content, mode and mtime with different file IDs')

        code = execute(binary, folder, exchange)
        after = identity(target)
        refused = code == 5 and after == protected
        retry = execute(binary, folder, lambda: None) if refused else None
        if operation == 'rename':
            require(identity(moved) == initial, 'Prior file changed')
        elif operation == 'replace' and actions == ['rename-pair']:
            require(identity(target.with_suffix('.displaced')) == initial, 'Displaced file changed')
        passed = refused and retry == 0 and target.read_bytes() == b'edited'
        return dict(operation=operation, actual=actions[0], original=initial, replacement=protected, after=after,
                    exit=code, retry=retry, passed=passed)


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    digest = sha(program)
    cases = [exercise(program, kind) for kind in ('rename', 'replace', 'appeared') for _ in range(4)]
    require(sha(program) == digest, 'Binary changed')
    passed = all(row['passed'] for row in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=digest, cases=cases, passed=passed,
                          forced_named_stage=True, formal_acceptance=False), indent=2))
    sys.exit(int(not passed))

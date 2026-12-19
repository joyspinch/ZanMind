"""Reconcile a local replacement checkpoint. Exit 1 for known residuals, 2 for invalid evidence."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_delivery import load, sha


def check(ok, detail):
    if not ok:
        raise ValueError(detail)


def integer(value):
    return type(value) is int


def anonymous(report, digest):
    check(report['sha256'] == digest and report['platform'] == 'linux' and report['passed'] is True,
          'Wrong anonymous writer or platform')
    check(report['power_loss_tested'] is False and report['after_link_tested'] is False,
          'The version callback cannot establish post-link or power loss behavior')
    expected = dict.fromkeys('commit add-acl remove-acl'.split(), 0)
    expected.update(dict.fromkeys('content same-bytes parent stage-mode stage-attr stage-data'.split(), 5))
    expected.update(kill=-9, readonly=4, xattr=3, hardlink=3)
    counts = dict.fromkeys(expected, 1)
    counts['kill'] = 8
    rows = report['cases']
    check(report['counts'] == counts == Counter(r['kind'] for r in rows), 'Incomplete replacement matrix')
    seen = set()
    for row in rows:
        pid, inode, code = row['pid'], row['inode'], row['exit']
        check(integer(pid) and pid > 0 and pid not in seen and integer(inode) and inode > 0,
              'Missing or repeated writer identity')
        seen.add(pid)
        check(integer(code) and code == expected[row['kind']], 'Unexpected writer result')
        check(integer(row['remaining']) and row['remaining'] == 0, 'Residual file before publication')
        if code:
            check(integer(row['retry']) and row['retry'] == 0, 'Missing successful retry')
        else:
            check(row['retry'] is None, 'Unexpected retry after commit')
    return dict(scope='Linux version callback before linkat', cases=len(rows), kills=counts['kill'],
                residuals=0, after_link_tested=False, power_loss_tested=False)


def protected(report, binaries):
    check(report['platform'] == 'win32' and report['passed'] is True and report['binaries'] == binaries
          and set(binaries) == {'replace', 'create', 'link'} and len(set(binaries.values())) == 3,
          'Wrong NTFS fixtures')
    check(report['formal_acceptance'] is False and report['power_loss_tested'] is False,
          'Local process exits only')
    expected = dict(kill=1, commit=0, empty=0, collision=5, conflict=5, content=5, readonly=4,
                    hardlink=3, stream=3, acl=6, held=6, **{'linked-kill': 1, 'same-bytes': 5})
    counts = Counter()
    for op, kinds in [('create', 'empty collision conflict'), ('replace', 'content same-bytes readonly hardlink stream acl held')]:
        for kind in ['kill'] * 8 + ['linked-kill'] * 4 + ['commit'] + kinds.split():
            counts[op, kind] += 1
    rows = report['cases']
    check(Counter((r['operation'], r['kind']) for r in rows) == counts, 'Incomplete NTFS matrix')
    payload = bytes(i % 251 for i in range(131073))
    for row in rows:
        kind, code = row['kind'], row['exit']
        check(integer(row['pid']) and row['pid'] > 0 and integer(code) and code == expected[kind],
              'Wrong NTFS writer result')
        check(row['exclusive'] is True and integer(row['remaining']) and row['remaining'] == 0,
              'Readable or residual NTFS stage')
        if kind == 'kill':
            check(integer(row['contender']) and row['contender'] == 6, 'Missing busy result')
        else:
            check(row['contender'] is None, 'Unexpected contender')
        if code and kind != 'linked-kill':
            check(integer(row['retry']) and row['retry'] == 0, 'Missing NTFS retry')
        else:
            check(row['retry'] is None, 'Retry could conceal lost publication')
        data = b'edited' if row['operation'] == 'replace' else payload
        if kind == 'linked-kill':
            data = b'published'
        elif kind == 'empty':
            data = b''
        check(row['sha256'] == hashlib.sha256(data).hexdigest(), 'Wrong NTFS published bytes')
    return dict(scope='Windows local NTFS', cases=len(rows), before_link_kills=16, after_link_kills=8,
                residuals=0, power_loss_tested=False)


def named(report, digest, platform, forced=False):
    check(report['sha256'] == digest and report['platform'] == platform, 'Wrong named writer or platform')
    check(report['formal_acceptance'] is False and report['power_loss_tested'] is False,
          'Unsupported named test scope')
    rows = report['cases']
    check(len(rows) == 8, 'Missing named interruption')
    original = hashlib.sha256(b'original').hexdigest()
    edited = hashlib.sha256(b'edited').hexdigest()
    seen = set()
    for row in rows:
        pid = row['owner']
        check(integer(pid) and pid > 0 and pid not in seen, 'Missing or repeated named writer')
        seen.add(pid)
        check(all(integer(row[k]) for k in ('forced_exit', 'contender', 'retry'))
              and row['forced_exit'] == (-9 if platform == 'linux' else 1)
              and row['contender'] == 6 and row['retry'] == 0, 'Invalid lock, termination or retry')
        before, after, residual = row['before'], row['after'], row['residual_stage']
        check(before['sha256'] == original and after['sha256'] == residual['sha256'] == edited
              and residual['inode'] != after['inode'] and residual['links'] == 1,
              'Missing distinct file containing the staged edit')
    return dict(scope='named fallback' if platform == 'linux' or forced else 'Windows default',
                result='failed', residuals=len(rows), retries_succeeded=len(rows))


def verify(index, directory):
    check(index['formal_acceptance'] is False and index['release_authorized'] is False,
          'Local checkpoint cannot authorize release')
    receipts = index['receipt_sha256']

    def checked(path):
        digest = sha(path)
        check(receipts[path.as_posix()] == digest, 'Changed ' + path.as_posix())
        return digest

    def evidence(folder, name, binary, key):
        path = folder / name
        checked(path)
        digest = checked(folder / binary)
        platform = folder.name.removeprefix('late-')
        check(index['platforms'][platform][key] == digest, 'Checkpoint binary mismatch')
        return load(path), digest

    linux = directory / 'late-linux'
    result = anonymous(*evidence(linux, 'anonymous.json', 'anonymous.exe', 'anonymous_barrier'))
    summary = index['platforms']['linux']
    check((summary['anonymous_before_link_cases'], summary['anonymous_killed'], summary['anonymous_residuals'])
          == (result['cases'], result['kills'], result['residuals']), 'Incorrect anonymous totals')
    failures = {}
    windows = index['platforms']['win']
    extra = {}
    if 'protected_binaries' in windows or (directory / 'late-win/protected.json').exists():
        folder = directory / 'late-win'
        binaries = {k: checked(folder / (name + '.exe')) for k, name in
                    [('create', 'create'), ('replace', 'protected'), ('link', 'link')]}
        check(binaries == windows['protected_binaries'] and windows['named_barrier'] not in binaries.values(),
              'Wrong protected checkpoint')
        checked(folder / 'protected.json')
        extra['protected'] = protected(load(folder / 'protected.json'), binaries)
        check(extra['protected'] == windows['protected'], 'Incorrect NTFS totals')
    for key, platform in (('win', 'win32'), ('linux', 'linux')):
        folder = directory / ('late-' + key)
        failure = named(*evidence(folder, 'interruption.json', 'barrier.exe', 'named_barrier'), platform,
                        forced=bool(extra))
        summary = index['platforms'][key]
        check(summary['named_forced_exit'] == failure['result']
              and summary['named_residuals'] == failure['residuals'], 'Incorrect named totals')
        failures[platform] = failure
    return dict(evidence_valid=True, anonymous=result, named=failures, **extra,
                formal_acceptance=False, release_authorized=False)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('checkpoint', type=Path)
    parser.add_argument('directory', type=Path, help='Run directory relative to the project root')
    args = parser.parse_args()
    try:
        result = verify(load(args.checkpoint), args.directory)
    except (ValueError, OSError, KeyError, TypeError, RuntimeError) as error:
        parser.error(str(error))
    print(json.dumps(result, indent=2))
    sys.exit(1 if any(case['residuals'] for case in result['named'].values()) else 0)

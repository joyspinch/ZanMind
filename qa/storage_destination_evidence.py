"""Recheck named-stage destination conflicts against the measured binaries."""
import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_delivery import load, require, sha


def document(record):
    require(isinstance(record, dict) and set(record) == {'inode', 'links', 'mode', 'mtime', 'sha256', 'flags'},
            'Missing document metadata')
    require(all(type(record[k]) is int and record[k] > 0 for k in ('inode', 'mode', 'mtime', 'links'))
            and record['links'] == 1 and record['sha256'] == hashlib.sha256(b'original').hexdigest(),
            'Incorrect document identity or content')


def validate(report, digest, platform):
    require(platform in ('win32', 'linux') and report['platform'] == platform and report['sha256'] == digest,
            'Wrong target or binary')
    require(report['forced_named_stage'] is True and report['formal_acceptance'] is False
            and report['passed'] is True, 'Invalid scope or failed run')
    methods = {'rename': {'rename-pair'}, 'replace': {'replace'}, 'appeared': {'create'}}
    if platform == 'win32':
        methods['replace'].add('rename-pair')
    rows = report['cases']
    require(Counter(row['operation'] for row in rows) == dict.fromkeys(methods, 4), 'Incomplete operation matrix')
    for row in rows:
        kind = row['operation']
        require(row['actual'] in methods[kind], 'Incorrect filesystem operation')
        require(row['passed'] is True and type(row['exit']) is int and row['exit'] == 5
                and type(row['retry']) is int and row['retry'] == 0, 'Missing conflict or retry')
        old, new, after = row['original'], row['replacement'], row['after']
        document(new)
        document(after)
        require(new == after, 'Concurrent edit was lost')
        if kind == 'appeared':
            require(old is None, 'Creation requires an absent target')
        else:
            document(old)
            require(old['inode'] != new['inode'] and old['mtime'] == new['mtime'] and old['mode'] == new['mode'],
                    'Substitution was not an independent file with matching content, mode and time')
    return dict(cases=len(rows), actual=dict(Counter(row['actual'] for row in rows)), sha256=digest)


def verify(index, directory):
    require(index['formal_acceptance'] is False and index['release_authorized'] is False,
            'A local probe cannot grant release approval')
    result = {}
    for key, platform in [('win', 'win32'), ('linux', 'linux')]:
        folder = directory / ('late-' + key)
        binary = folder / 'barrier.exe'
        report = folder / 'destination_identity.json'
        for path in (binary, report):
            require(sha(path) == index['receipt_sha256'][path.as_posix()], 'Changed ' + str(path))
        summary = index['platforms'][key]
        require(summary['named_barrier'] == sha(binary), 'Different named writer')
        result[key] = validate(load(report), summary['named_barrier'], platform)
        require(result[key] == summary['destination_identity'], 'Incorrect destination conflict summary')
    return dict(forced_named_stage=True, formal_acceptance=False, platforms=result)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('directory', type=Path)
    args = parser.parse_args()
    print(json.dumps(verify(load(args.index), args.directory), indent=2))

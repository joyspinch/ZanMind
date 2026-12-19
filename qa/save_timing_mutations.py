"""Exercise offline timing checks on disposable copies of successful Linux traces."""
import argparse
from copy import deepcopy
import json
from pathlib import Path
import shutil
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from save_timing_evidence import load, require, sha, verify


def exercise(folder, expected, rounds, cache_pair):
    verify(folder, expected, rounds, cache_pair)
    report = load(folder / 'report.json')
    key = 'default-000'
    rejected = []
    with tempfile.TemporaryDirectory(prefix='timing-negative-') as tmp:
        root = Path(tmp)
        for name in ('display.txt', 'report.json'):
            shutil.copyfile(folder / name, root / name)
        # Tests below must fail in the first case, before looking at unrelated samples.
        shutil.copytree(folder / key, root / key)
        case = root / key

        def reject(label, reason, mutate, filename='report.json'):
            path = root / filename if filename == 'report.json' else case / filename
            original = path.read_bytes()
            try:
                data = load(path)
                mutate(data)
                path.write_text(json.dumps(data))
                if filename == 'timing.json':
                    updated = deepcopy(report)
                    updated['cases'][key]['timing'] = sha(path)
                    (root / 'report.json').write_text(json.dumps(updated))
                try:
                    verify(root, expected, rounds, cache_pair)
                except ValueError as error:
                    require(reason in str(error), f'{label} rejected for unrelated reason: {error}')
                    rejected.append(label)
                else:
                    raise AssertionError(f'Accepted {label}')
            finally:
                path.write_bytes(original)
                shutil.copyfile(folder / 'report.json', root / 'report.json')

        for field, value in [('complete', False), ('sha256', 'wrong'), ('final_sha256', 'wrong'),
                             ('cache_pair', not cache_pair), ('failures', {'cpu': 'timeout'})]:
            reject(field, 'incomplete experiment', lambda data: data.update({field: value}))
        reject('missing case', 'incomplete experiment', lambda data: data['cases'].pop(key))
        reject('external network', 'Xvfb', lambda data: data['environment']['interfaces'].append('eth0:'))
        for field, reason in [('timing', 'process trace'), ('saved', 'ordinary.xmind'),
                              ('draft', 'draft-before-save'), ('max_threads', 'thread count'), ('ready', 'ready')]:
            reject(field, reason, lambda data: data['cases'][key].update({field: 0}))
        if cache_pair:
            reject('warm fresh cache', 'cache continuity',
                   lambda data: data['cases'][key]['cache_before'].update(files=1))
        for field, value in [('pid', -1), ('exit', 1), ('killed', True), ('backend', 'cpu')]:
            reject(field, 'process trace', lambda data: data.update({field: value}), 'exit.json')
        reject('skipped action', 'events', lambda data: data['events'].pop(5), 'timing.json')
        reject('clock reversed', 'event time', lambda data: data['events'][5].update(seconds=0), 'timing.json')
        reject('CPU counter reset', 'counters', lambda data: data['events'][5].update(cpu_ticks=0), 'timing.json')
    return rejected


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--rounds', required=True, type=int)
    parser.add_argument('--cache-pair', action='store_true')
    args = parser.parse_args()
    rejected = exercise(args.folder, sha(args.source), args.rounds, args.cache_pair)
    print(json.dumps(dict(rejected=rejected, count=len(rejected)), indent=2))

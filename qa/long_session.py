"""Reconcile long-run evidence with the exact local delivery checked before launch."""
import argparse
import hashlib
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_delivery import (load, portable_idle_evidence, require, sha, soak_evidence,
                             soak_exit_evidence)


def checked_receipt(index, suffix):
    paths = [Path(name) for name in index['receipt_sha256'] if name.endswith('/' + suffix)]
    require(len(paths) == 1, f'Expected one indexed {suffix}')
    path = paths[0]
    require(sha(path) == index['receipt_sha256'][path.as_posix()], f'Changed {suffix}')
    return load(path)


def check_start(index, initial, first):
    active = initial['checkpoint']
    cases = initial['portable']
    require(initial['session'] == index['long_interaction'] and set(cases) == {'default', 'cpu'},
            'Mismatched initial sessions')
    for role, state in [('interaction', active), *cases.items()]:
        require(state['sha256'] == index['windows_exe'] and state['input_sha256'] == active['input_sha256']
                and state['pid'] == first['processes'][role]['pid'], f'Wrong startup identity for {role}')
    require(active['rest_seconds'] == 120 and active['total'] == 1450
            and all(case['requested'] == 172800 for case in cases.values()), 'Wrong recorded test plan')


def verify(index, *, startup_only=False):
    delivery = checked_receipt(index, 'verified.json')
    win = checked_receipt(index, 'release.json')
    initial = checked_receipt(index, 'long-initial.json')
    require(all(delivery[k] == index[k] for k in
                ('sdk_zip', 'compiler', 'manifest', 'windows_exe', 'linux_elf', 'packages')),
            'Different candidate or SDK')
    require(win['testedExe'] == index['windows_exe'] and win['inputs']['sdk/compiler'] == index['compiler']
            and win['packages'] == {k: v for k, v in index['packages'].items() if k.endswith(('.msi', '.zip'))},
            'Wrong Windows delivery')
    root = Path('build/test_artifacts')
    active, idle = (root / index[key] for key in ('long_interaction', 'long_idle'))
    log = Path(index['long_exits'])
    with log.open('rb') as stream:
        header = stream.readline()
    require(hashlib.sha256(header).hexdigest() == index['observer_header_sha256'], 'Changed observer startup')
    check_start(index, initial, json.loads(header))
    exe = Path(index['pinned_exe'])
    require(sha(exe) == sha(idle / 'portable/ZanMind.exe') == index['windows_exe'], 'Changed program')
    if startup_only:
        return dict(scope='startup only', windows_exe=index['windows_exe'], formal_acceptance=False)
    require((active / 'summary.json').is_file() and (idle / 'report.json').is_file(),
            'Long sessions unfinished')
    exits = soak_exit_evidence(log, active, idle)
    interaction = soak_evidence(active, index['windows_exe'], long_run=True)
    portable = portable_idle_evidence(idle, win)
    for label, state in [('interaction', load(active / 'summary.json')),
                         *load(idle / 'report.json')['cases'].items()]:
        before = initial['checkpoint'] if label == 'interaction' else initial['portable'][label]
        require(all(before[k] == state[k] for k in ('start', 'pid', 'input_sha256', 'sha256')),
                f'Changed {label} session')
    return dict(scope='local Windows long runs only', windows_exe=index['windows_exe'],
                formal_acceptance=False, interaction=interaction, portable=portable, exits=exits)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('index', type=Path)
    parser.add_argument('--startup-only', action='store_true')
    args = parser.parse_args()
    print(json.dumps(verify(load(args.index), startup_only=args.startup_only), indent=2))

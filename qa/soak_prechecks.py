"""Compare completed short Windows memory prechecks, retaining failed trends in the report."""
import argparse
import csv
import json
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import JUMP, idle_summary, jump, summarize
from verify_delivery import load, require, sha, soak_checkpoint, soak_interactions, soak_timeline


def counters(row):
    return {key: int(row['private_bytes']) / 2**20 if key == 'private_mib' else int(row[key])
            for key in JUMP}


def inspect_run(folder, expected):
    report = load(folder / 'summary.json')
    require(report['mode'] == 'modal-soak' and report['exit'] == 0 and not report.get('terminated_by_runner')
            and report['sha256'] == report['final_sha256'] == expected and report['jump_thresholds'] == JUMP
            and report['rest_seconds'] > 0 and report['idle_seconds'] > 0
            and report['verified'] == report['sample_count'] == report['warmup'] + report['cycles'],
            f'Incomplete precheck or wrong program in {folder}')
    with (folder / 'samples.csv').open(encoding='utf-8', newline='') as file:
        rows = list(csv.DictReader(file))
    log = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    diagnostics = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    require(log[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
            and not any(msg in diagnostics for msg in ('guard (', 'fatal (', 'Unhandled exception')),
            'Invalid precheck termination')
    ends = [row for row in rows if row['cycle_end']]
    require([int(row['cycle_end']) for row in ends] == list(range(1, report['verified'] + 1)),
            'Precheck cycle number mismatch')
    timeline = soak_timeline(report, rows, log)
    soak_checkpoint(folder, report, ends[-1])
    soak_interactions(folder, report, log)
    samples = [counters(row) for row in ends]
    idle = [(float(row['seconds']), counters(row)) for row in rows if row['phase'] == 'idle']
    require(idle and idle[0][0] > float(ends[-1]['seconds']), 'Missing precheck idle tail')
    measured = range(report['warmup'], len(samples))
    events = [event for i in measured if (event := jump(i+1, samples[i-1], samples[i]))]
    tail = idle_summary(idle, report['idle_seconds'], samples[-1], events)
    computed = {k: report[k] for k in ('warmup', 'cycles', 'verified', 'rest_seconds', 'elapsed_seconds')}
    computed.update(jumps=events, idle=tail)
    summarize(samples, computed)
    for key in ('jumps', 'unresolved_jumps', 'private_mib', 'handles', 'idle', 'passed', 'error'):
        require(computed.get(key) == report.get(key), f'Precheck {key} differs from samples in {folder}')
    return dict(session=folder.name, passed=report['passed'], reason=report.get('error'),
                document=report['input_sha256'], idle_seconds=report['idle_seconds'],
                cycle_mib=[s['private_mib'] for s in samples], tail_mib=tail['tail_median']['private_mib'],
                unresolved=computed['unresolved_jumps'], timeline=timeline,
                report=sha(folder / 'summary.json'), samples=sha(folder / 'samples.csv'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--same-archive', action='store_true', help='Also compare ZIP bytes including timestamps')
    parser.add_argument('sessions', type=Path, nargs='+')
    args = parser.parse_args()
    exe = sha(args.exe)
    results = [inspect_run(folder, exe) for folder in args.sessions]
    require(len({r['report'] for r in results}) == len(results), 'Repeated precheck')
    if args.same_archive:
        require(len({r['document'] for r in results}) == 1, 'Different input archive bytes')
    failures = [r['session'] for r in results if not r['passed']]
    print(json.dumps(dict(scope='diagnostic prechecks only', program=exe, sessions=results,
                          failures=failures), indent=2))
    sys.exit(1 if failures else 0)

"""Reconcile isolated Linux save traces. Timings are observations, not release gates."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import sys
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from recovery_save import check_edit
from verify_delivery import load, require, sha, verify_xvfb


def verify_case(folder, record):
    mode, number = folder.name.split('-')
    backend = 'cpu' if mode == 'cpu' else 'default'
    trace = load(folder / 'timing.json')
    status = load(folder / 'exit.json')
    require('trace_error' not in trace and sha(folder / 'timing.json') == record['timing']
            and type(trace['pid']) is int and trace['pid'] == status['pid'] > 0
            and type(status['exit']) is int and status['exit'] == 0 and status['killed'] is False
            and status['backend'] == backend, f'Bad process trace in {folder.name}')
    errors = (folder / 'diagnostics.log').read_text(encoding='utf8', errors='replace')
    active = {b['name'] for b in load(folder / 'ready.json')['inputTargets'] if b['visible'] and b['enabled']}
    require(not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
            and {'Save', 'BtnBoard'} <= active and not any(n.startswith('Recovery') for n in active)
            and not any((folder / 'ZanMind/recovery').iterdir()) and not any(folder.glob('.zanmind-*.tmp')),
            f'Unexpected UI, diagnostics or leftover document in {folder.name}')
    for field, file in [('draft', 'draft-before-save.xmind'), ('saved', 'ordinary.xmind')]:
        path = folder / file
        require(sha(path) == record[field], f'Changed {file}')
        with zipfile.ZipFile(path) as archive:
            require(archive.testzip() is None, f'Unreadable {file}')
        check_edit(path)

    steps = ['wait 2200', 'redraw full']
    for button in ('BtnBoard', 'Board1Item0Right', 'BoardClose'):
        steps.extend([f'clickid {button}', 'wait 350', 'redraw full'])
    steps.extend(['wait 6200', 'dump tree ready.json', 'wait 1600', 'clickid Save',
                  'wait 350', 'redraw full', 'wait 1800', 'quit'])
    header = f'# UiDriver session: /tmp/{mode}/{backend}-{number}/steps.txt ({len(steps)+1} lines)'
    expected = [header] + [f'clickid @{s[8:]} (retained)' if s.startswith('clickid ')
                           else s.replace('dump tree ', 'dump tree -> ') for s in steps]
    expected.append('DONE pass=0 fail=0 command_errors=0')
    events = trace['events']
    require((folder / 'steps.txt').read_text().splitlines() == steps
            and (folder / 'results.log').read_text().splitlines() == expected == [e['event'] for e in events],
            f'Incomplete events in {folder.name}')
    elapsed = record['elapsed']
    hz = trace['ticks_per_second']
    require(type(hz) is int and hz > 0 and 0 < elapsed <= 35, 'Invalid clock or total duration')
    seconds = ticks = 0
    for event in events:
        t = event['seconds']
        require(math.isfinite(t) and seconds <= t <= elapsed + .001, 'Invalid event time')
        seconds = t
        # The OS can reap the process before the final two log lines are sampled.
        if event['event'] in expected[-2:] and 'threads' not in event and 'cpu_ticks' not in event:
            continue
        require(type(event['threads']) is int and event['threads'] > 0
                and type(event['cpu_ticks']) is int and event['cpu_ticks'] >= ticks, 'Bad process counters')
        ticks = event['cpu_ticks']
    wait = events[expected.index('wait 6200')]
    ready = events[expected.index('dump tree -> ready.json')]
    save = events[expected.index('clickid @Save (retained)')]
    require(ready['seconds'] == record['ready'] <= 24
            and record['max_threads'] == max(e.get('threads', 0) for e in events), 'Bad ready or thread count')
    return dict(before_wait=wait['seconds'], wait_to_ready=ready['seconds'] - wait['seconds'],
                ready=ready['seconds'], save_to_exit=elapsed - save['seconds'], total=elapsed,
                cpu_before_wait=wait['cpu_ticks'] / hz, cpu_at_ready=ready['cpu_ticks'] / hz)


def verify(folder, expected, rounds, cache_pair):
    report = load(folder / 'report.json')
    verify_xvfb(folder, report['environment'])
    modes = ['default', 'reuse'] if cache_pair else ['default', 'mesa2', 'cpu']
    cases = report['cases']
    require(report['complete'] is True and report['failures'] == {}
            and report['sha256'] == report['final_sha256'] == expected
            and report.get('cache_pair', False) is cache_pair and report['rounds'] == rounds
            and 1 <= rounds <= 12 and set(cases) == {f'{m}-{i:03}' for m in modes for i in range(rounds)},
            'Wrong build or incomplete experiment')
    summary = {}
    for mode in modes:
        samples = []
        empty = dict(bytes=0, files=0)
        previous = empty
        for i in range(rounds):
            key = f'{mode}-{i:03}'
            record = cases[key]
            if cache_pair:
                after = record['cache_after']
                require(record['cache_before'] == previous and after['bytes'] > 0 and after['files'] > 0,
                        f'Missing cache continuity in {key}')
                if mode == 'reuse':
                    previous = after
            samples.append(verify_case(folder / key, record))
        summary[mode] = {}
        for field in samples[0]:
            values = [s[field] for s in samples]
            summary[mode][field] = dict(median=round(median(values), 5), maximum=round(max(values), 5))
    return dict(formal_acceptance=False, report_sha256=sha(folder / 'report.json'), linux_elf=expected,
                seconds=summary, cases=len(cases))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', type=Path)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--rounds', type=int, required=True, choices=range(1, 13))
    parser.add_argument('--cache-pair', action='store_true')
    args = parser.parse_args()
    print(json.dumps(verify(args.folder, sha(args.source), args.rounds, args.cache_pair), indent=2))

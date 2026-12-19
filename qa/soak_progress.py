"""Read a checkpointed Windows interaction run without treating it as complete."""
import argparse
from contextlib import closing
import csv
import ctypes as ct
from ctypes import wintypes as win
from datetime import datetime
import json
import os
from pathlib import Path
from statistics import median
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import Sampler, jump
from soak_prechecks import counters
from soak_steps import steps, verify_cycle
from verify_delivery import load, require, sha


def running(state, exe, max_age):
    age = (datetime.now().astimezone() - datetime.fromisoformat(state['timestamp'])).total_seconds()
    require(-5 <= age <= max_age, 'Stale checkpoint. Check the process and raw logs.')
    require(os.name == 'nt' and type(state['pid']) is int and state['pid'] > 0, 'Expected a Windows process')
    with closing(Sampler(state['pid'])) as sampler:
        query = sampler.kernel.QueryFullProcessImageNameW
        query.argtypes = [win.HANDLE, win.DWORD, win.LPWSTR, ct.POINTER(win.DWORD)]
        buf = ct.create_unicode_buffer(32768)
        size = win.DWORD(len(buf))
        require(not sampler.exited(0) and query(sampler.handle, 0, buf, ct.byref(size))
                and Path(buf.value).resolve() == exe.resolve(), 'Process exited or PID belongs to another program')


def portable_progress(folder, expected):
    exe = folder / 'portable/ZanMind.exe'
    require(not (folder / 'report.json').exists() and sha(exe) == expected, 'Finished or unrelated portable run')
    result = {}
    for backend in ('default', 'cpu'):
        case = folder / backend
        state = load(case / 'progress.json')
        require(state['sha256'] == expected and state['backend'] == backend and state['requested'] >= 172800
                and state['input_sha256'] == sha(case / 'ZanMind/soak.xmind') and not (case / 'exit.json').exists(),
                'Incorrect idle input or terminated process')
        running(state, exe, 75)
        require(state['samples'] >= 2 and state['gaps'] == 0, 'Missing or interrupted idle sampling')
        last = None
        maximum = 0
        with (case / 'samples.jsonl').open(encoding='utf-8') as stream:
            for _ in range(state['samples']):
                row = json.loads(stream.readline())
                if last is None:
                    require(row == state['first'], 'Incorrect first idle sample')
                else:
                    gap = row['wall'] - last['wall']
                    require(0 < gap <= 5, 'Idle sampling gap')
                    maximum = max(maximum, gap)
                last = row
        require(last == state['latest'] and maximum == state['max_gap']
                and last['wall'] - state['first']['wall'] == state['elapsed'], 'Unmatched idle checkpoint')
        result[backend] = state
    require(all(result['default'][key] != result['cpu'][key] for key in ('pid', 'hwnd')),
            'Reused idle process or window')
    return result


def following_rest(event, rows, start, seconds):
    """Describe the next scheduled rest without deciding the final idle gate."""
    # The driver switches back to fast sampling two seconds before the end.
    if not rows or rows[-1][0] - start < seconds - 4 or rows[-1][0] - start > seconds:
        return None
    tail = [sample for t, sample in rows if t >= rows[-1][0] - 3]
    if len(tail) < 3:
        return None
    values = {key: median(row[key] for row in tail) for key in event['metrics']}
    return dict(seconds_after_cycle=round(rows[-1][0] - start, 3), tail_samples=len(tail),
                tail_median=values, delta_from_before={k: v - event['before'][k] for k, v in values.items()})


def inspect(folder, exe, *, warmup=10, idle=60):
    state = load(folder / 'progress.json')
    count, total, rest = (state[k] for k in ('verified', 'total', 'rest_seconds'))
    require(0 < count <= total and 0 < warmup < total and rest > 0, 'Invalid progress')
    require(state['sha256'] == sha(exe) and state['input_sha256'] == sha(folder / 'ZanMind/soak.xmind'),
            'Different executable or document')
    require((folder / 'steps.txt').read_text(encoding='utf-8').splitlines() == list(steps(total, idle, warmup, rest)),
            'Different interaction plan')
    require(not state['sampling_gaps'], 'Interrupted measurement')
    require(not (folder / 'summary.json').exists(), 'Completed or failed run. Inspect summary.json and final evidence.')
    start, end = (datetime.fromisoformat(state[key]) for key in ('start', 'timestamp'))
    require(start.tzinfo and end.tzinfo and abs((end - start).total_seconds() - state['elapsed']) <= 5,
            'Checkpoint time differs from elapsed time')
    # Only the prefix up to this checkpoint has been flushed by the writer.
    ends, rests, jumps = [], [], []
    previous = cycle_start = max_gap = 0
    with (folder / 'samples.csv').open(encoding='utf-8', newline='') as stream:
        for row in csv.DictReader(stream):
            t = float(row['seconds'])
            require(0 < t - previous <= 5, 'Discontinuous sampling')
            max_gap = max(max_gap, t - previous)
            previous = t
            sample = counters(row)
            require(0 < sample['private_mib'] <= 1536 and 0 < sample['handles'] <= 8000
                    and sample['threads'] > 0 and min(sample.values()) >= 0, 'Invalid resource sample')
            if row['phase'] == 'rest':
                rests.append((t, sample))
            if not row['cycle_end']:
                continue
            n = len(ends) + 1
            require(int(row['cycle_end']) == n and row['phase'] == ('warmup' if n <= warmup else 'measure'),
                    'Unexpected cycle end')
            if n > warmup:
                require(t - cycle_start >= rest and (rest <= 3 or rests), 'Missing rest interval')
                if jumps and jumps[-1]['cycle'] == n - 1:
                    jumps[-1]['following_rest'] = following_rest(jumps[-1], rests, cycle_start, rest)
                if event := jump(n, ends[-1], sample):
                    tail = [v['private_mib'] for sec, v in rests if sec >= rests[-1][0] - 3]
                    event['preceding_rest_tail_mib'] = median(tail) if tail else None
                    jumps.append(event)
            ends.append(sample)
            rests.clear()
            cycle_start = t
            if n == count:
                break
    require(len(ends) == count and cycle_start == state['elapsed'] and ends[-1] == state['latest'],
            'Checkpoint does not match CSV')
    verify_cycle(folder, count)
    running(state, exe, rest + idle + 60)
    return dict(scope='interim observations only', session=folder.name, checkpoint=state,
                measured=max(0, count - warmup), planned=total - warmup,
                max_gap_seconds=round(max_gap, 3), jumps_pending_final_idle=jumps)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--portable-idle', type=Path, help='Check both running 48-hour portable windows as well')
    parser.add_argument('folder', type=Path)
    opts = parser.parse_args()
    observations = inspect(opts.folder, opts.exe)
    if opts.portable_idle:
        observations['portable'] = portable_progress(opts.portable_idle, observations['checkpoint']['sha256'])
    print(json.dumps(observations, indent=2))

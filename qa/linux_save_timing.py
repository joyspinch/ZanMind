"""Time individual save steps on an isolated Linux Xvfb display, using synthetic data."""
import argparse
from contextlib import contextmanager
import json
import os
from pathlib import Path
import resource
import shutil
import subprocess
import sys
import tempfile
from threading import Event, Thread
import time

HERE = Path(__file__).resolve()
sys.path.insert(0, str(HERE.parent))
from linux_smoke import BASE, ISOLATE, check_server, digest
from recovery_save import desktop_process, run


def trace(proc, folder, start, done, result):
    """Sample only the disposable child. Never change the driver's timeouts."""
    log = folder / 'results.log'
    task = Path('/proc') / str(proc.pid)
    seen = 0
    while True:
        try:
            raw = log.read_bytes() if log.exists() else b''
            lines = raw[:raw.rfind(b'\n') + 1].decode('utf-8').splitlines()
            if len(lines) > seen:
                elapsed = round(time.monotonic() - start, 4)
                snapshot = dict(seconds=elapsed)
                if (task / 'stat').exists():
                    try:
                        fields = (task / 'stat').read_bytes().rsplit(b') ', 1)[1].split()
                        snapshot.update(cpu_ticks=int(fields[11]) + int(fields[12]), threads=int(fields[17]))
                    except FileNotFoundError:
                        pass
                result['events'].extend(dict(snapshot, event=line) for line in lines[seen:])
                seen = len(lines)
            if done.is_set():
                return
            done.wait(.05)
        except Exception as exc:
            result['trace_error'] = repr(exc)
            return


@contextmanager
def timed_launch(args, env, folder):
    stop = Event()
    data = dict(events=[], ticks_per_second=os.sysconf('SC_CLK_TCK'))
    start = time.monotonic()
    try:
        with desktop_process(args, env, folder) as proc:
            data['pid'] = proc.pid
            observer = Thread(target=trace, args=(proc, folder, start, stop, data))
            observer.start()
            try:
                yield proc
            finally:
                stop.set()
                observer.join()
    finally:
        (folder / 'timing.json').write_text(json.dumps(data, indent=2))


def cache_stats(folder):
    files = [p.stat().st_size for p in folder.rglob('*') if p.is_file()]
    return dict(files=len(files), bytes=sum(files))


def exercise(source, rounds, cache_pair):
    report = dict(environment=check_server(), sha256=digest(source), rounds=rounds,
                  cpus=len(os.sched_getaffinity(0)), cache_pair=cache_pair,
                  cases={}, failures={}, complete=False)
    # Keep an empty home per case. In the cache experiment only, reuse one
    # Mesa directory across fresh profiles within this isolated tmpfs.
    modes = ['default', 'reuse'] if cache_pair else ['default', 'mesa2', 'cpu']
    for i in range(rounds):
        offset = i % len(modes)
        for mode in modes[offset:] + modes[:offset]:
            base = Path('/tmp') / mode
            base.mkdir(exist_ok=True)
            backend = 'cpu' if mode == 'cpu' else 'default'
            key = f'{mode}-{i:03}'
            folder = base / f'{backend}-{i:03}'
            if mode == 'mesa2':
                os.environ['LP_NUM_THREADS'] = '2'
            else:
                os.environ.pop('LP_NUM_THREADS', None)
            if cache_pair:
                cache = Path('/tmp') / ('mesa-reuse' if mode == 'reuse' else f'mesa-{i}')
                cache.mkdir(exist_ok=True)
                os.environ['MESA_SHADER_CACHE_DIR'] = str(cache)
                before = cache_stats(cache)
            try:
                record = run(source, base, backend, i, launch=timed_launch)
                log = (folder / 'results.log').read_text().splitlines()
                timing = json.loads((folder / 'timing.json').read_bytes())
                events = timing['events']
                if 'trace_error' in timing or [e['event'] for e in events] != log:
                    raise ValueError('Incomplete timing trace')
                ready, = (e for e in events if e['event'] == 'dump tree -> ready.json')
                record.update(ready=ready['seconds'], timing=digest(folder / 'timing.json'),
                              max_threads=max(e.get('threads', 0) for e in events))
                if cache_pair:
                    record.update(cache_before=before, cache_after=cache_stats(cache))
                report['cases'][key] = record
                print('PASS', key, record['ready'], record['elapsed'], record['max_threads'], flush=True)
            except Exception as exc:
                report['failures'][key] = repr(exc)
                print('FAIL', key, repr(exc), flush=True)
            finally:
                shutil.copytree(folder, Path.cwd() / key, copy_function=shutil.copyfile,
                                ignore=shutil.ignore_patterns('.cache'), symlinks=True)
                Path('report.json').write_text(json.dumps(report, indent=2))
    report.update(complete=True, final_sha256=digest(source))
    Path('report.json').write_text(json.dumps(report, indent=2))
    return int(bool(report['failures']) or report['sha256'] != report['final_sha256'])


if __name__ == '__main__':
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--source', required=True, type=Path)
    parser.add_argument('--rounds', type=int, choices=range(1, 13), default=3)
    parser.add_argument('--cache-pair', action='store_true', help='Compare fresh and shared local Mesa caches')
    parser.add_argument('--virtual', action='store_true', help=argparse.SUPPRESS)
    args = parser.parse_args()
    exe = args.source.resolve(strict=True)
    if args.virtual and Path.cwd().parent == BASE and Path.cwd().name.startswith('save-timing-'):
        sys.exit(exercise(exe, args.rounds, args.cache_pair))
    if args.virtual or os.geteuid() == 0:
        parser.error('Run as a normal Linux user')
    out = tempfile.mkdtemp(dir=BASE, prefix='save-timing-')
    print(out, flush=True)
    sys.exit(subprocess.call(['unshare', '-Urnm', '--propagation', 'private', 'sh', '-ec',
                              ISOLATE, 'save-timing', sys.executable, '-I', '-B', HERE, '--virtual',
                              '--source', exe, '--rounds', str(args.rounds),
                              *(['--cache-pair'] if args.cache_pair else [])], cwd=out,
                             env={'PATH': '/usr/bin:/bin', 'LC_ALL': 'C.UTF-8',
                                  'PARENT_NET': os.readlink('/proc/self/ns/net'),
                                  'PARENT_MNT': os.readlink('/proc/self/ns/mnt')}))

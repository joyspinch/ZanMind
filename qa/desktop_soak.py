"""Run a single Windows ZanMind session with repeated modal and zoom cycles."""
import argparse
from contextlib import closing
import csv
import ctypes as ct
from ctypes import wintypes as win
from datetime import datetime
import hashlib
import json
import os
from pathlib import Path
import re
from statistics import linear_regression, median
import subprocess
import sys
import tempfile
import time
import zipfile

sys.dont_write_bytecode = True
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_ai import EXE, OUTPUT, ROOT
sys.path.insert(0, str(Path(__file__).resolve().parent))
from soak_steps import document_content, steps, verify_cycle


def publish_checkpoint(folder, state):
    """A concurrent status read can temporarily block MoveFileExW on Windows."""
    partial = folder / 'progress.tmp'
    partial.write_text(json.dumps(state, indent=2), encoding='utf-8')
    for attempt in range(11):
        try:
            partial.replace(folder / 'progress.json')
            return
        except PermissionError as exc:
            if getattr(exc, 'winerror', None) not in (5, 32) or attempt == 10:
                raise
            time.sleep(.02)


class ProcessMemoryCountersEx(ct.Structure):
    _fields_ = [('cb', win.DWORD), ('PageFaultCount', win.DWORD)] + [
        (name, ct.c_size_t) for name in (
            'PeakWorkingSetSize', 'WorkingSetSize', 'QuotaPeakPagedPoolUsage',
            'QuotaPagedPoolUsage', 'QuotaPeakNonPagedPoolUsage', 'QuotaNonPagedPoolUsage',
            'PagefileUsage', 'PeakPagefileUsage', 'PrivateUsage')]


class ProcessEntry32W(ct.Structure):
    _fields_ = [('dwSize', win.DWORD), ('cntUsage', win.DWORD), ('th32ProcessID', win.DWORD),
                ('th32DefaultHeapID', ct.c_size_t), ('th32ModuleID', win.DWORD),
                ('cntThreads', win.DWORD), ('th32ParentProcessID', win.DWORD),
                ('pcPriClassBase', win.LONG), ('dwFlags', win.DWORD), ('szExeFile', win.WCHAR * 260)]


class Sampler:
    def __init__(self, pid):
        self.pid = pid
        kernel = self.kernel = ct.WinDLL('kernel32', use_last_error=True)
        kernel.OpenProcess.argtypes = [win.DWORD, win.BOOL, win.DWORD]
        kernel.OpenProcess.restype = win.HANDLE
        kernel.CloseHandle.argtypes = [win.HANDLE]
        kernel.WaitForSingleObject.argtypes = [win.HANDLE, win.DWORD]
        kernel.WaitForSingleObject.restype = win.DWORD
        kernel.GetProcessHandleCount.argtypes = [win.HANDLE, ct.POINTER(win.DWORD)]
        kernel.CreateToolhelp32Snapshot.argtypes = [win.DWORD, win.DWORD]
        kernel.CreateToolhelp32Snapshot.restype = win.HANDLE
        for func in (kernel.Process32FirstW, kernel.Process32NextW):
            func.argtypes = [win.HANDLE, ct.POINTER(ProcessEntry32W)]
        self.memory = ct.WinDLL('psapi', use_last_error=True).GetProcessMemoryInfo
        self.memory.argtypes = [win.HANDLE, ct.POINTER(ProcessMemoryCountersEx), win.DWORD]
        self.gui = ct.WinDLL('user32', use_last_error=True).GetGuiResources
        self.gui.argtypes = [win.HANDLE, win.DWORD]
        self.gui.restype = win.DWORD
        # SYNCHRONIZE | PROCESS_QUERY_INFORMATION | PROCESS_VM_READ
        self.handle = kernel.OpenProcess(0x100000 | 0x0400 | 0x0010, False, pid)
        if not self.handle:
            raise ct.WinError(ct.get_last_error())

    def close(self):
        self.kernel.CloseHandle(self.handle)

    def exited(self, timeout_ms):
        status = self.kernel.WaitForSingleObject(self.handle, timeout_ms)
        if status not in (0, 258):  # WAIT_OBJECT_0, WAIT_TIMEOUT
            raise ct.WinError(ct.get_last_error())
        return status == 0

    def threads(self):
        k = self.kernel
        snapshot = k.CreateToolhelp32Snapshot(2, 0)  # TH32CS_SNAPPROCESS
        if snapshot == win.HANDLE(-1).value:
            raise ct.WinError(ct.get_last_error())
        try:
            entry = ProcessEntry32W()
            entry.dwSize = ct.sizeof(entry)
            found = k.Process32FirstW(snapshot, ct.byref(entry))
            while found:
                if entry.th32ProcessID == self.pid:
                    return entry.cntThreads
                found = k.Process32NextW(snapshot, ct.byref(entry))
            raise ct.WinError(ct.get_last_error())
        finally:
            k.CloseHandle(snapshot)

    def objects(self, flag):
        ct.set_last_error(0)  # A console process can legitimately own zero objects.
        count = self.gui(self.handle, flag)
        if not count and ct.get_last_error():
            raise ct.WinError(ct.get_last_error())
        return count

    def read(self):
        counts = ProcessMemoryCountersEx()
        counts.cb = ct.sizeof(counts)
        handles = win.DWORD()
        if not (self.memory(self.handle, ct.byref(counts), counts.cb)
                and self.kernel.GetProcessHandleCount(self.handle, ct.byref(handles))):
            raise ct.WinError(ct.get_last_error())
        return dict(private_mib=counts.PrivateUsage / 2**20, handles=handles.value,
                    threads=self.threads(), gdi_objects=self.objects(0), user_objects=self.objects(1))


JUMP = dict(private_mib=4, handles=16, threads=4, gdi_objects=8, user_objects=8)
QUICK_DUMP_RE = re.compile(r'^dump tree -> quick-(?P<request>\d+)\.json$')


def difference(after, before):
    return {key: after[key] - before[key] for key in before}


def jump(cycle, before, after):
    delta = difference(after, before)
    metrics = [key for key, change in delta.items() if change >= JUMP[key]]
    if metrics:
        return dict(cycle=cycle, metrics=metrics, before=before, after=after, delta=delta)


def completed_present_requests(text):
    """Return redraws whose following dump ran after UiDriver's present gate."""
    pending = False
    requests = []
    for line in text.splitlines():
        if line == 'redraw full':
            if pending:
                return []
            pending = True
            continue
        match = QUICK_DUMP_RE.match(line)
        if match and not pending:
            return []
        if pending and match:
            requests.append(int(match.group('request')))
            pending = False
    return requests


def validate_quick_dumps(folder, requests):
    missing = [f'quick-{request}.json' for request in requests
               if not (folder / f'quick-{request}.json').is_file()]
    if missing:
        raise RuntimeError(f'Missing driver completion dumps: {missing[:3]}')


def validate_present_requests(text, expected):
    requests = completed_present_requests(text)
    expected_requests = list(range(1, expected + 1))
    if requests != expected_requests:
        raise RuntimeError(f'Expected driver submissions {expected_requests[-3:]}, got {requests[-3:]}')
    return requests


def resource_csv_header():
    return ['seconds', 'phase', 'cycle_end', 'private_bytes', 'handles',
            'threads', 'gdi_objects', 'user_objects']


def idle_summary(rows, seconds, final_cycle, jumps):
    # rows are (monotonic elapsed seconds, counters) between the two UI markers.
    if (len(rows) < 3 or rows[-1][0] - rows[0][0] < seconds - 0.5
            or any(b[0] - a[0] > 1 for a, b in zip(rows, rows[1:]))):
        raise RuntimeError('Insufficient idle coverage')
    tail = [row for t, row in rows if t >= rows[-1][0] - 3]
    if len(tail) < 3:
        raise RuntimeError('Insufficient idle tail samples')
    end = {key: median(row[key] for row in tail) for key in final_cycle}
    for event in jumps:
        residual = difference(end, event['before'])
        event['idle_residual'] = residual
        event['recovered'] = {key: residual[key] <= event['delta'][key] / 4 for key in event['metrics']}
    return dict(samples=len(rows), span_seconds=round(rows[-1][0] - rows[0][0], 3),
                tail_samples=len(tail), last_cycle=final_cycle, tail_median=end,
                delta_from_last_cycle=difference(end, final_cycle))


def observe(pid, folder, total, warmup, samples, report):
    idle_seconds = report['idle_seconds']
    rest_seconds = report.get('rest_seconds', 0)
    idle_start, idle_end = folder / 'idle-start.json', folder / 'idle-end.json'
    idle_rows = []
    cycle = 1
    start = last = previous = time.monotonic()
    interval_ms = 100
    with closing(Sampler(pid)) as sampler, (folder / 'samples.csv').open(
            'w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(resource_csv_header())
        while not sampler.exited(interval_ms):
            now = time.monotonic()
            if rest_seconds and now - previous > 5:
                report.setdefault('sampling_gaps', []).append(dict(cycle=cycle, seconds=round(now - previous, 3)))
                stream.flush()
            previous = now
            rest = rest_seconds if warmup < cycle <= total else 0
            if now - last > 45 + rest + (idle_seconds if cycle > total else 0):
                raise TimeoutError(f'No progress before cycle {cycle} or exit')
            # Reduce process enumeration during planned rests. Resume fast
            # sampling before UI automation can reach the next cycle marker.
            resting = now - last < rest - 2
            interval_ms = 1000 if resting else 100
            # The script stays on the restored canvas for 500 ms after each marker.
            marker = folder / f'{cycle}-end.json'
            complete = False
            if cycle <= total and marker.is_file():
                age = time.time() - marker.stat().st_mtime
                if age > 0.45:
                    raise RuntimeError(f'Missed sampling window at cycle {cycle}')
                complete = age >= 0.1
            phase = 'warmup' if cycle <= warmup else 'measure' if cycle <= total else 'exit'
            if resting:
                phase = 'rest'
            if cycle > total and idle_seconds and not idle_end.is_file():
                phase = 'idle' if idle_start.is_file() else 'settle'
            try:
                row = sampler.read()
            except OSError:
                if sampler.exited(500):
                    break
                raise
            elapsed = round(now - start, 3)
            writer.writerow([elapsed, phase, cycle if complete else '', int(row['private_mib'] * 2**20),
                             row['handles'], row['threads'], row['gdi_objects'], row['user_objects']])
            if phase == 'idle':
                idle_rows.append((elapsed, row))
            if phase == 'measure':
                report['last_active'] = row
            if row['private_mib'] > 1536 or row['handles'] > 8000:
                raise RuntimeError('Safety stop above 1536 MiB or 8000 handles')
            if complete:
                stream.flush()
                if cycle > warmup:
                    event = jump(cycle, samples[-1], row)
                    if event:
                        report['jumps'].append(event)
                        print('JUMP', event, flush=True)
                samples.append(row)
                verify_cycle(folder, cycle)
                report['verified'] = cycle
                if rest_seconds:
                    checkpoint = dict(start=report['start'], timestamp=timestamp(), pid=pid, sha256=report['sha256'],
                                      input_sha256=report['input_sha256'], verified=cycle, total=total,
                                      elapsed=elapsed, rest_seconds=rest_seconds, latest=row,
                                      sampling_gaps=report.get('sampling_gaps', []))
                    publish_checkpoint(folder, checkpoint)
                print(f"{phase} {cycle}/{total}  {row['private_mib']:.2f} MiB  {row['handles']} handles  "
                      f"{row['threads']} threads  GDI {row['gdi_objects']} USER {row['user_objects']}", flush=True)
                last = now
                cycle += 1
    report['elapsed_seconds'] = round(time.monotonic() - start, 3)
    if idle_seconds and len(samples) == total:
        if not idle_start.is_file() or not idle_end.is_file():
            raise RuntimeError('Missing idle marker')
        report['idle'] = idle_summary(idle_rows, idle_seconds, samples[-1], report['jumps'])


def write_stuck(folder, detail):
    (folder / 'stuck.json').write_text(
        json.dumps(detail, indent=2, ensure_ascii=False) + '\n', encoding='utf-8')


def observe_quick(pid, folder, redraws, report):
    """Sample resources until the driver proves every redraw was presented."""
    samples = []
    start = time.monotonic()
    last_progress = start
    log_path = folder / 'results.log'
    with closing(Sampler(pid)) as sampler, (folder / 'redraw_samples.csv').open(
            'w', newline='', encoding='utf-8') as stream:
        writer = csv.writer(stream)
        writer.writerow(['seconds', 'observed_requests', 'private_bytes', 'handles',
                         'threads', 'gdi_objects', 'user_objects'])
        while True:
            exited = sampler.exited(20)
            now = time.monotonic()
            log = log_path.read_text(encoding='utf-8', errors='replace') if log_path.exists() else ''
            requests = completed_present_requests(log)
            if len(requests) > report['quick']['observed_requests']:
                report['quick']['observed_requests'] = len(requests)
                report['quick']['driver_requests'] = requests
                last_progress = now
            if exited:
                break
            try:
                row = sampler.read()
            except OSError:
                if sampler.exited(500):
                    break
                raise
            elapsed = round(now - start, 3)
            writer.writerow([elapsed, len(requests), int(row['private_mib'] * 2**20),
                             row['handles'], row['threads'], row['gdi_objects'], row['user_objects']])
            stream.flush()
            samples.append((elapsed, row, len(requests)))
            if row['private_mib'] > 1536 or row['handles'] > 8000:
                detail = dict(reason='safety_limit', expected=redraws, observed=len(requests),
                              seconds=elapsed, last=row, tail=samples[-20:])
                write_stuck(folder, detail)
                report['quick']['stuck'] = detail
                raise RuntimeError('Quick redraw safety limit exceeded')
            timeout = report['redraw_timeout']
            if len(requests) < redraws and now - last_progress > timeout:
                detail = dict(reason='driver_progress_timeout', expected=redraws, observed=len(requests),
                              seconds=elapsed, last=row, tail=samples[-20:])
                write_stuck(folder, detail)
                report['quick']['stuck'] = detail
                raise TimeoutError(f'No driver present after request {len(requests) + 1} for {timeout}s')
            if len(requests) >= redraws and now - last_progress > report['quick']['exit_timeout']:
                detail = dict(reason='process_exit_timeout', expected=redraws, observed=len(requests),
                              seconds=elapsed, last=row, tail=samples[-20:])
                write_stuck(folder, detail)
                report['quick']['stuck'] = detail
                raise TimeoutError(f'All redraws presented but process did not exit for '
                                   f"{report['quick']['exit_timeout']}s")
        final_log = log_path.read_text(encoding='utf-8', errors='replace') if log_path.exists() else ''
        requests = validate_present_requests(final_log, redraws)
        validate_quick_dumps(folder, requests)
        report['quick']['observed_requests'] = len(requests)
        report['quick']['driver_requests'] = requests
        report['quick']['samples'] = len(samples)
        report['quick']['sample_seconds'] = round(time.monotonic() - start, 3)
        report['quick']['resource_ranges'] = {
            key: [min(row[1][key] for row in samples), max(row[1][key] for row in samples)]
            for key in samples[0][1]} if samples else {}
        return samples


def quick_redraw_steps(redraws):
    # The startup wait lets the first window settle. There is no fixed wait
    # between redraw commands. The following dump is dispatched only after
    # UiDriver's waitFullPresent gate has observed the actual presentation.
    yield 'wait 1000'
    for request in range(1, redraws + 1):
        yield 'redraw full'
        yield f'dump tree quick-{request}.json'
    yield 'quit'


def fixture(profile):
    doc = profile / 'soak.xmind'
    with zipfile.ZipFile(doc, 'w') as archive:
        entry = zipfile.ZipInfo('content.json')
        entry.create_system = 0
        archive.writestr(entry, document_content())
    return doc


def trend(values, limit, floor, rate):
    window = max(1, len(values) // 5)
    first, last = median(values[:window]), median(values[-window:])
    delta = last - first
    slope = linear_regression(range(len(values)), values).slope
    return dict(window=window, first_median=first, last_median=last, delta=delta,
                min=min(values), max=max(values), slope_per_cycle=slope,
                limit=limit, floor=floor, rate=rate,
                failed=delta > limit or (delta > floor and slope > rate))


def timestamp():
    return datetime.now().astimezone().isoformat(timespec='seconds')


def run_session(folder, total, report, samples):
    # Mirror test_ai.run's isolated settings. File-backed streams keep a long
    # session from blocking on full pipes while the parent samples the process.
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_UI_'))}
    for key in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    if report['mode'] == 'quick-redraw':
        commands = quick_redraw_steps(report['redraws'])
    else:
        commands = steps(total, report['idle_seconds'], report['warmup'], report['rest_seconds'])
    script.write_text('\n'.join(commands) + '\n', encoding='utf-8')
    url = 'http://127.0.0.1:1/v1'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en', ZANMIND_AI_BASE_URL=url,
               ZANMIND_AI_MODEL='offline-demo', ZANMIND_AI_PROTOCOL='openai', ZANMIND_AI_API_KEY='local-test')
    profile = folder / 'ZanMind'
    profile.mkdir()
    config = profile / 'settings.json'
    prefs = dict(language='en', aiModel='offline-demo', aiBaseUrl=url, aiProtocol='openai')
    config.write_text(json.dumps(prefs), encoding='utf-8')
    doc = fixture(profile)
    report['input_sha256'] = hashlib.sha256(doc.read_bytes()).hexdigest()
    diagnostics = folder / 'diagnostics.log'
    with diagnostics.open('wb') as output, subprocess.Popen(
            [report['executable'], str(doc)], cwd=ROOT, env=env,
            stdout=output, stderr=subprocess.STDOUT) as proc:
        report['pid'] = proc.pid
        try:
            if report['mode'] == 'quick-redraw':
                observe_quick(proc.pid, folder, report['redraws'], report)
            else:
                observe(proc.pid, folder, total, report['warmup'], samples, report)
        finally:
            if proc.poll() is None:
                proc.kill()
                report['terminated_by_runner'] = True
            report['exit'] = proc.wait(timeout=10)
    if report['exit'] != 0:
        raise RuntimeError(f"ZanMind exit {report['exit']}, see diagnostics.log")
    if re.search(r'guard \(|fatal \(|Unhandled exception', diagnostics.read_text(encoding='utf-8', errors='replace')):
        raise RuntimeError('Runtime failure in diagnostics.log')
    log = (folder / 'results.log').read_text(encoding='utf-8')
    if not re.search(r'quit\s+DONE pass=\d+ fail=0 command_errors=0\s*\Z', log):
        raise RuntimeError('Missing clean UiDriver termination')
    if report['mode'] == 'quick-redraw':
        requests = validate_present_requests(log, report['redraws'])
        validate_quick_dumps(folder, requests)
    elif len(samples) != total:
        raise RuntimeError(f'Expected {total} cycle samples, got {len(samples)}')
    if hashlib.sha256(doc.read_bytes()).hexdigest() != report['input_sha256']:
        raise RuntimeError('Input changed')
    if 'aiApiKey' in json.loads(config.read_text(encoding='utf-8')):
        raise RuntimeError('Unexpected persisted API key')


def summarize(samples, report):
    warmup = report['warmup']
    if report.get('rest_seconds'):
        if report.get('sampling_gaps'):
            report.setdefault('error', 'Sampling interrupted for more than five seconds')
        if report.get('elapsed_seconds', 0) < report['rest_seconds'] * report['cycles']:
            report.setdefault('error', 'Missing planned rest time')
    report['warmup_samples_mib_handles'] = [(r['private_mib'], r['handles']) for r in samples[:warmup]]
    measured = samples[warmup:]
    if len(measured) >= 2:
        report['private_mib'] = trend([r['private_mib'] for r in measured], 32, 8, 0.25)
        report['handles'] = trend([r['handles'] for r in measured], 16, 4, 0.10)
        if report['private_mib']['failed'] or report['handles']['failed']:
            report.setdefault('error', 'Trend limit exceeded')
    if measured:
        report['cycle_ranges'] = {key: [min(r[key] for r in measured), max(r[key] for r in measured)]
                                  for key in measured[0]}
    # A hang may never produce the next cycle marker. Keep that comparison
    # distinct from verified cycle-end samples and from shutdown observations.
    if samples and len(samples) < warmup + report['cycles'] and 'last_active' in report:
        report['incomplete_jump'] = jump(len(samples) + 1, samples[-1], report['last_active'])
    report['has_jump'] = bool(report['jumps'] or report.get('incomplete_jump'))
    report['unresolved_jumps'] = [
        dict(cycle=event['cycle'], metric=key,
             reason='no_idle_evidence' if key not in event.get('recovered', {}) else 'above_baseline')
        for event in report['jumps'] for key in event['metrics']
        if event.get('recovered', {}).get(key) is not True
    ]
    if report['unresolved_jumps']:
        report.setdefault('error', 'Resource jumps require review; see unresolved_jumps')
    report['passed'] = 'error' not in report and report['verified'] == warmup + report['cycles']
    report.update(finish=timestamp(), sample_count=len(samples))


def summarize_quick(report):
    quick = report['quick']
    report['has_jump'] = False
    report['passed'] = ('error' not in report
                        and quick.get('observed_requests') == report['redraws']
                        and quick.get('driver_requests') == list(range(1, report['redraws'] + 1)))
    report.update(finish=timestamp(), sample_count=quick.get('samples', 0))


def self_test(idle_seconds):
    """Only observe this Python PID. No application, desktop input or test files."""
    import threading

    with closing(Sampler(os.getpid())) as sampler:
        before = sampler.read()
        stop = threading.Event()
        workers = [threading.Thread(target=stop.wait) for _ in range(4)]
        try:
            for worker in workers:
                worker.start()
            busy = sampler.read()
        finally:
            stop.set()
            for worker in workers:
                worker.join()
        print('Python PID', os.getpid(), 'before', before, 'with workers', busy, flush=True)
        if busy['threads'] < before['threads'] + 4 or any(v < 0 for v in busy.values()):
            raise RuntimeError('Invalid counters or missing worker threads')
        if idle_seconds:
            rows = []
            start = time.monotonic()
            while time.monotonic() - start < idle_seconds:
                time.sleep(0.1)
                rows.append((time.monotonic() - start, sampler.read()))
            event = jump(1, before, busy)
            print('Python idle', idle_summary(rows, idle_seconds, busy, [event]), event['recovered'])
            if not event['recovered']['threads']:
                raise RuntimeError('Python worker threads did not return to baseline')

    low = dict(private_mib=104, handles=318, threads=8, gdi_objects=12, user_objects=30)
    high = dict(private_mib=110, handles=422, threads=12, gdi_objects=20, user_objects=38)
    curve = [low] * 106 + [high] * 4
    events = [e for i in range(10, len(curve)) if (e := jump(i + 1, curve[i - 1], curve[i]))]
    report = dict(warmup=10, cycles=100, verified=110, jumps=events)
    summarize(curve, report)
    if not (not report['passed'] and report['has_jump'] and len(events) == 1
            and {item['reason'] for item in report['unresolved_jumps']} == {'no_idle_evidence'}
            and events[0]['cycle'] == 107 and set(events[0]['metrics']) == set(JUMP)):
        raise RuntimeError('Late jump without idle evidence missed')
    for end, expected in [(low, True), (high, False)]:
        rows = [(i / 10, high if i < 200 else end) for i in range(300)]
        idle_summary(rows, 30, high, events)
        if set(events[0]['recovered'].values()) != {expected}:
            raise RuntimeError('Incorrect recovery classification')
        report = dict(warmup=10, cycles=100, verified=110, jumps=events)
        summarize(curve, report)
        if report['passed'] != expected or len(report['unresolved_jumps']) != (0 if expected else len(JUMP)):
            raise RuntimeError('Incorrect verdict after idle')
    if jump(2, high, low) or jump(2, low, dict(low, handles=333)):
        raise RuntimeError('Drop or sub-threshold noise marked as jump')
    if not trend(list(range(100)), 16, 4, 0.1)['failed']:
        raise RuntimeError('Sustained growth missed')
    quick_log = '\n'.join(
        f'redraw full\ndump tree -> quick-{i}.json'
        for i in range(1, 6))
    assert validate_present_requests(quick_log, 5) == [1, 2, 3, 4, 5]
    for bad in ('redraw full', quick_log.replace('quick-3', 'quick-4')):
        try:
            validate_present_requests(bad, 5)
        except RuntimeError:
            pass
        else:
            raise AssertionError('Invalid driver submission accepted')
    print('PASS: Python counters, late jump, idle recovery, persistent jump, noise and growth')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--warmup', type=int, default=10)
    parser.add_argument('--cycles', type=int, default=100, help='measured cycles after warmup')
    parser.add_argument('--idle-seconds', type=int, default=0, help='idle after final cycle, e.g. 30 (default 0)')
    parser.add_argument('--rest-seconds', type=int, default=0, help='rest before each measured modal cycle')
    parser.add_argument('--quick-redraw', action='store_true',
                        help='continuous redraw full mode, without inter-redraw waits')
    parser.add_argument('--redraws', type=int, default=100,
                        help='quick-redraw present requests (default 100)')
    parser.add_argument('--redraw-timeout', type=float, default=45,
                        help='seconds without a new driver present before quick mode stops')
    parser.add_argument('--output-dir', type=Path,
                        help='exact empty directory for this run instead of a generated one')
    parser.add_argument('--diagnostic-exe', type=Path,
                        help='independent executable to launch instead of build/ZanMind.exe')
    parser.add_argument('--self-test', action='store_true', help='only sample Python and test synthetic curves')
    args = parser.parse_args()
    if os.name != 'nt' or sys.version_info < (3, 10):
        parser.error('Requires Windows and Python 3.10+')
    if args.warmup < 1 or args.cycles < 2:
        parser.error('Need at least one warmup and two measured cycles')
    if not 0 <= args.idle_seconds <= 1800:
        parser.error('Idle seconds must be in 0..1800')
    if not 0 <= args.rest_seconds <= 1800 or (args.quick_redraw and args.rest_seconds):
        parser.error('Rest seconds must be in 0..1800 and only apply to modal cycles')
    if args.redraws < 2 or args.redraws > 100000:
        parser.error('Redraws must be in 2..100000')
    if args.redraw_timeout <= 0 or args.redraw_timeout > 3600:
        parser.error('Redraw timeout must be in (0, 3600]')
    if args.self_test:
        self_test(args.idle_seconds)
        return 0
    executable = (args.diagnostic_exe or EXE).expanduser().resolve()
    if not executable.is_file():
        parser.error(f'Executable not found: {executable}')
    if args.output_dir:
        folder = args.output_dir.expanduser().resolve()
        if folder.exists() and any(folder.iterdir()):
            parser.error(f'Output directory must be empty: {folder}')
        folder.mkdir(parents=True, exist_ok=True)
    else:
        folder = None
    total = args.warmup + args.cycles
    OUTPUT.mkdir(parents=True, exist_ok=True)
    report = dict(start=timestamp(), executable=str(executable),
                  exe=str(executable), sha256=hashlib.sha256(executable.read_bytes()).hexdigest(),
                  warmup=args.warmup, cycles=args.cycles, verified=0, passed=False,
                  idle_seconds=args.idle_seconds, rest_seconds=args.rest_seconds, jump_thresholds=JUMP, jumps=[],
                  mode='quick-redraw' if args.quick_redraw else 'modal-soak',
                  redraws=args.redraws, redraw_timeout=args.redraw_timeout,
                  quick={'expected_requests': args.redraws, 'observed_requests': 0,
                         'driver_requests': [], 'exit_timeout': 5})
    samples = []
    if folder is None:
        folder = Path(tempfile.mkdtemp(prefix='desktop-soak-', dir=OUTPUT))
    print('Running', folder, flush=True)
    try:
        run_session(folder, total, report, samples)
        report['final_sha256'] = hashlib.sha256(executable.read_bytes()).hexdigest()
        if report['sha256'] != report['final_sha256']:
            raise RuntimeError('Executable changed during test')
    except (Exception, KeyboardInterrupt) as error:
        report['error'] = f'{type(error).__name__}: {str(error)[:1000]}'
    finally:
        if report['mode'] == 'quick-redraw':
            summarize_quick(report)
        else:
            summarize(samples, report)
        text = json.dumps(report, indent=2, ensure_ascii=False)
        (folder / 'summary.json').write_text(text + '\n', encoding='utf-8')
        print(text, flush=True)
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    sys.exit(main())

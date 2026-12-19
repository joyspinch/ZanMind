"""Exercise concurrent cold recovery or saving on a private Windows desktop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import contextmanager
import ctypes as ct
import json
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
import recovery_startup as startup
import recovery_save
from verify_delivery import parallel_recovery_evidence, require, runtime_session, sha
from windows_desktop import desktop_name


def run(exe, save):
    require(desktop_name().startswith('ZanMindQA'), 'Launch with qa/windows_desktop.py')
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.GetCurrentProcess.restype = ct.c_void_p
    process = ct.c_void_p(kernel.GetCurrentProcess())

    def affinity(handle):
        allowed, system = ct.c_size_t(), ct.c_size_t()
        if not kernel.GetProcessAffinityMask(handle, ct.byref(allowed), ct.byref(system)):
            raise ct.WinError(ct.get_last_error())
        return allowed.value

    def set_mask(mask):
        if not kernel.SetProcessAffinityMask(process, ct.c_size_t(mask)):
            raise ct.WinError(ct.get_last_error())

    full = affinity(process)
    bits = [1 << i for i in range(full.bit_length()) if full & (1 << i)]
    require(len(bits) >= 4, 'Need at least four logical processors')
    prefix = 'save-parallel-' if save else 'recovery-parallel-'
    root = Path(tempfile.mkdtemp(prefix=prefix, dir=startup.OUTPUT))
    print(root, flush=True)
    report = dict(complete=False, allowed_mask=full, batches=[], sha256=sha(exe))
    scenario = recovery_save if save else startup
    original = scenario.desktop_process
    if save:
        report.update(rounds=16, cases={}, failures={}, passed=False)

    @contextmanager
    def observed(args, env, folder):
        with original(args, env, folder) as child:
            row = rows[folder.name]
            row.update(pid=child.pid, mask=affinity(ct.c_void_p(int(child._handle))), running=time.monotonic())
            if save:
                # The save probe needs the live process to inspect its draft before clicking Save.
                yield child
                return
            # Record a lower bound using the last observation before process exit.
            while child.poll() is None:
                row['before_exit'] = time.monotonic()
                if row['before_exit'] - row['running'] > 15:
                    raise RuntimeError('Recovery timeout')
                time.sleep(.05)
            yield child

    def one(key):
        mode, index = key.split('-')
        try:
            if save:
                # run binds its default launcher at import time. Pass the observer
                # explicitly so every save records the actual child and CPU mask.
                result = recovery_save.run(exe, root, mode, int(index), launch=observed)
                report['cases'][key] = result
            else:
                rows[key]['draft'] = startup.run(exe, root, mode, int(index))
            require(rows[key].get('pid', 0) > 0 and rows[key].get('mask') == mask
                    and 'running' in rows[key], f'Missing or incorrect process observation for {key}')
            rows[key]['runtime'] = runtime_session(root / key)
        except Exception as exc:
            rows[key]['error'] = str(exc)

    if not save:
        startup.desktop_process = observed
    try:
        for i in range(8 if save else 32):
            mask = sum(bits[-(1, 2, 4, len(bits))[i % 4]:])
            set_mask(mask)
            rows = {f'{mode}-{2*i+j:03}': {} for mode in ('default', 'cpu') for j in range(2)}
            with ThreadPoolExecutor(max_workers=4) as pool:
                list(pool.map(one, rows))
            report['batches'].append(dict(mask=mask, cases=rows))
            (root / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            require(not any('error' in row for row in rows.values()), f'Failed parallel recovery in batch {i}')
            print('PASS batch', i, 'logical cores', mask.bit_count(), flush=True)
    finally:
        if not save:
            startup.desktop_process = original
        set_mask(full)
    report.update(complete=True, final_sha256=sha(exe))
    if save:
        report.update(passed=report['sha256'] == report['final_sha256'])
    (root / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(parallel_recovery_evidence(root, report['sha256'], save=save))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', required=True, type=Path)
    parser.add_argument('--session', type=Path)
    parser.add_argument('--save', action='store_true', help='Repeat live draft, save, redraw and quit')
    opts = parser.parse_args()
    if opts.session:
        print(parallel_recovery_evidence(opts.session, sha(opts.exe), save=opts.save))
    else:
        run(opts.exe.resolve(strict=True), opts.save)

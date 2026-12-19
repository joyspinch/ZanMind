"""Exercise repeated asynchronous recovery offers, checking lock ownership at every turn."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import ctypes as ct
from ctypes import wintypes as win
import json
import os
from pathlib import Path
import sys
import tempfile
import time
from uuid import uuid4

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
from save_identity import check, digest
from test_recovery import EXE, OUTPUT, archive, desktop_process, hold_lock, lock_path
from windows_desktop import desktop_name


def held(paths):
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    kernel.CreateFileW.argtypes = [win.LPCWSTR, win.DWORD, win.DWORD, win.LPVOID, win.DWORD, win.DWORD, win.HANDLE]
    kernel.CreateFileW.restype = win.HANDLE
    kernel.CloseHandle.argtypes = [win.HANDLE]
    busy = []
    for path in paths:
        # GENERIC_READ, share read/write/delete, OPEN_EXISTING.
        handle = kernel.CreateFileW(str(lock_path(path)), 0x80000000, 7, None, 3, 0, None)
        if handle != win.HANDLE(-1).value:
            kernel.CloseHandle(handle)
            continue
        error = ct.get_last_error()
        if error == 32:  # ERROR_SHARING_VIOLATION
            busy.append(path.name)
        elif error != 2:  # ERROR_FILE_NOT_FOUND
            raise ct.WinError(error)
    return busy


def run(exe, base, backend, turns):
    folder = base / backend
    history = folder / 'ZanMind/recovery'
    history.mkdir(parents=True)
    paths = [history / f'{9800000000000-i}-{uuid4()}.xmind' for i in range(5)]
    for i, path in enumerate(paths):
        if i == 2:
            path.write_bytes(b'incomplete')
        else:
            archive(path, f'Offer {i}', invalid_manifest=(i == 0))
    valid = [paths[i] for i in (0, 3, 4)]
    original = {p.name: digest(p) for p in paths}
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for name in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[name] = str(folder)
    script = folder / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
    if backend == 'cpu':
        env['ZAN_GUI_BACKEND'] = backend
    steps = ['wait 2200']
    for i in range(turns):
        steps += ['redraw full', f'dump tree {i}.json', 'wait 350',
                  'clickid RecoveryNext' if i+1 < turns else 'clickid RecoveryLater', 'wait 400']
    steps += ['redraw full', 'dump tree dismissed.json', 'wait 350', 'quit', '']
    script.write_text('\n'.join(steps), encoding='utf-8')
    with hold_lock(paths[1]), desktop_process([exe], env, folder) as proc, (
            folder / 'locks.jsonl').open('x', encoding='utf-8') as trace:
        for i in range(turns + 1):
            marker = folder / (f'{i}.json' if i < turns else 'dismissed.json')
            deadline = time.monotonic() + (12 if i == 0 else 5)
            while not marker.exists() and proc.poll() is None and time.monotonic() < deadline:
                time.sleep(.02)
            check(marker.exists(), f'Missing {backend} offer {i}')
            locks = held(paths)
            trace.write(json.dumps(dict(turn=i, held=locks)) + '\n')
            trace.flush()
            check(locks == ([valid[i % len(valid)].name] if i < turns else []),
                  f'Wrong lock at {backend} offer {i}: {locks}')
        proc.wait(timeout=8)
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    check(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
          and events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0']
          and events.count('clickid @RecoveryNext (retained)') == turns - 1
          and events.count('clickid @RecoveryLater (retained)') == 1, 'Invalid recovery run')
    for i in range(turns + 1):
        marker = folder / (f'{i}.json' if i < turns else 'dismissed.json')
        controls = json.loads(marker.read_bytes())['inputTargets']
        visible = sorted(c['name'] for c in controls if c['visible'] and c['enabled']
                         and c['name'].startswith('Recovery'))
        check(visible == (['RecoveryLater', 'RecoveryNext', 'RecoveryRestore'] if i < turns else []),
              f'Incorrect dialog at {backend} offer {i}')
    check(original == {p.name: digest(p) for p in history.glob('*.xmind')} and not held(paths),
          'Lost draft, changed bytes or retained lock')
    return dict(pid=proc.pid, turns=turns, drafts=original, locks_sha256=digest(folder / 'locks.jsonl'))


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=EXE)
    parser.add_argument('--turns', type=int, default=60)
    args = parser.parse_args()
    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA') and 4 <= args.turns <= 1000,
          'Use qa/windows_desktop.py with 4..1000 offers')
    program = args.exe.resolve(strict=True)
    base = Path(tempfile.mkdtemp(dir=OUTPUT, prefix='recovery-rotation-'))
    print(base, flush=True)
    report = dict(sha256=digest(program), cases={}, failures={})
    with ThreadPoolExecutor(max_workers=2) as pool:
        cases = {b: pool.submit(run, program, base, b, args.turns) for b in ('default', 'cpu')}
        for backend, future in cases.items():
            try:
                report['cases'][backend] = future.result()
            except Exception as exc:
                report['failures'][backend] = repr(exc)
    report['final_sha256'] = digest(program)
    (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print(report['failures'] or 'PASS')
    sys.exit(int(bool(report['failures']) or report['sha256'] != report['final_sha256']))

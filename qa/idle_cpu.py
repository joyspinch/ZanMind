"""Measure Windows process CPU with and without a UiDriver wait on a private desktop."""
import argparse
from contextlib import closing
import ctypes as ct
from ctypes import wintypes as win
import hashlib
import json
import os
from pathlib import Path
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import EXE, OUTPUT, Sampler, fixture
from test_ai import desktop_process
from windows_desktop import desktop_name


def digest(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def window(user, pid):
    found = []
    owned = []

    @ct.WINFUNCTYPE(win.BOOL, win.HWND, win.LPARAM)
    def visit(handle, param):
        owner = win.DWORD()
        user.GetWindowThreadProcessId(handle, ct.byref(owner))
        if owner.value == pid:
            visible = bool(user.IsWindowVisible(handle))
            kind = ct.create_unicode_buffer(256)
            if not user.GetClassNameW(handle, kind, len(kind)):
                return False
            # Windows may attach visible IME indicators to the app process.
            # Only the Zan GUI main window is eligible for the WM_CLOSE below.
            if visible and kind.value == 'ZanGuiApp':
                found.append(handle)
            owned.append(dict(handle=handle, visible=visible, kind=kind.value))
        return True

    if not user.EnumWindows(visit, 0):
        raise ct.WinError(ct.get_last_error())
    if len(found) != 1:
        raise RuntimeError(f'Expected one visible ZanGuiApp for PID {pid}, found {len(found)}: {owned}')
    return found[0]


def sample(sampler):
    times = [ct.c_uint64() for _ in range(4)]
    get_times = sampler.kernel.GetProcessTimes
    get_times.argtypes = [win.HANDLE] + [ct.POINTER(ct.c_uint64)] * 4
    if not get_times(sampler.handle, *(ct.byref(t) for t in times)):
        raise ct.WinError(ct.get_last_error())
    return dict(wall=time.monotonic(), kernel=times[2].value * 1e-7, user=times[3].value * 1e-7,
                **sampler.read())


def window_api():
    user = ct.WinDLL('user32', use_last_error=True)
    user.GetWindowThreadProcessId.argtypes = [win.HWND, ct.POINTER(win.DWORD)]
    user.GetClassNameW.argtypes = [win.HWND, win.LPWSTR, ct.c_int]
    user.IsWindowVisible.argtypes = [win.HWND]
    user.PostMessageW.argtypes = [win.HWND, win.UINT, win.WPARAM, win.LPARAM]
    return user


def exercise(exe, folder, backend, scripted):
    user = window_api()
    profile = folder / 'ZanMind'
    profile.mkdir(parents=True)
    doc = fixture(profile)
    source = digest(doc)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for name in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[name] = str(folder)
    env['ZANMIND_LANG'] = 'en'
    if backend == 'cpu':
        env['ZAN_GUI_BACKEND'] = 'cpu'
    if scripted:
        script = folder / 'steps.txt'
        script.write_text('wait 18000\nquit\n', encoding='utf-8')
        env['ZAN_UI_SCRIPT'] = str(script)
    start = time.monotonic()
    with desktop_process([exe, doc], env, folder) as proc:
        time.sleep(4)
        handle = window(user, proc.pid)
        with closing(Sampler(proc.pid)) as sampler:
            rows = [sample(sampler)]
            for _ in range(10):
                time.sleep(1)
                rows.append(sample(sampler))
        if proc.poll() is not None or handle != window(user, proc.pid):
            raise RuntimeError('Test window did not remain open')
        if not scripted and not user.PostMessageW(handle, 0x10, 0, 0):  # WM_CLOSE
            raise ct.WinError(ct.get_last_error())
        proc.wait(timeout=12)
    elapsed = time.monotonic() - start
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    if proc.returncode or digest(doc) != source or any(
            s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')):
        raise RuntimeError('Invalid exit, diagnostics or document')
    if scripted:
        events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
        if elapsed < 18 or events[-3:] != ['wait 18000', 'quit', 'DONE pass=0 fail=0 command_errors=0']:
            raise RuntimeError('Script did not complete the requested wait')
    cpu = sum(rows[-1][k] - rows[0][k] for k in ('kernel', 'user'))
    duration = rows[-1]['wall'] - rows[0]['wall']
    return dict(pid=proc.pid, logical_cores=cpu/duration, samples=rows, seconds=duration,
                process_seconds=elapsed, input_sha256=source)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=EXE)
    args = parser.parse_args()
    if os.name != 'nt' or not desktop_name().startswith('ZanMindQA'):
        parser.error('Use qa/windows_desktop.py')
    program = args.exe.resolve(strict=True)
    base = Path(tempfile.mkdtemp(dir=OUTPUT, prefix='idle-cpu-'))
    print(base, flush=True)
    report = dict(sha256=digest(program), observations={})
    for backend in ('default', 'cpu'):
        for scripted in (False, True):
            key = backend + ('-script' if scripted else '-normal')
            result = exercise(program, base / key, backend, scripted)
            report['observations'][key] = result
            print(key, round(result['logical_cores'], 4), flush=True)
            report['final_sha256'] = digest(program)
            (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
            if report['final_sha256'] != report['sha256']:
                raise RuntimeError('Executable changed during measurement')

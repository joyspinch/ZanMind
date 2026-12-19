"""Run a local ZanMind QA command on a fresh Windows desktop without switching input."""
import argparse
import ctypes as ct
from ctypes import wintypes as w
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import uuid


ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/test_artifacts'


class Startup(ct.Structure):
    _fields_ = [('cb', w.DWORD), ('reserved', w.LPWSTR), ('desktop', w.LPWSTR), ('title', w.LPWSTR),
                ('coords', w.DWORD * 7), ('flags', w.DWORD), ('show', w.WORD), ('size', w.WORD),
                ('reserved2', w.LPVOID), ('stdin', w.HANDLE), ('stdout', w.HANDLE), ('stderr', w.HANDLE)]


class Process(ct.Structure):
    _fields_ = [('process', w.HANDLE), ('thread', w.HANDLE), ('pid', w.DWORD), ('tid', w.DWORD)]


def desktop_name():
    user = ct.WinDLL('user32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    user.GetThreadDesktop.argtypes = [w.DWORD]
    user.GetThreadDesktop.restype = w.HANDLE
    user.GetUserObjectInformationW.argtypes = [w.HANDLE, ct.c_int, w.LPVOID, w.DWORD, ct.POINTER(w.DWORD)]
    desk = user.GetThreadDesktop(kernel.GetCurrentThreadId())
    result = ct.create_unicode_buffer(256)
    needed = w.DWORD()
    if not desk or not user.GetUserObjectInformationW(desk, 2, result, ct.sizeof(result), ct.byref(needed)):
        raise ct.WinError(ct.get_last_error())
    return result.value


def launch(folder, name, args):
    user = ct.WinDLL('user32', use_last_error=True)
    kernel = ct.WinDLL('kernel32', use_last_error=True)
    user.CreateDesktopW.argtypes = [w.LPCWSTR, w.LPCWSTR, w.LPVOID, w.DWORD, w.DWORD, w.LPVOID]
    user.CreateDesktopW.restype = w.HANDLE
    user.CloseDesktop.argtypes = [w.HANDLE]
    kernel.CreateProcessW.argtypes = [w.LPCWSTR, w.LPWSTR, w.LPVOID, w.LPVOID, w.BOOL, w.DWORD,
                                     w.LPVOID, w.LPCWSTR, ct.POINTER(Startup), ct.POINTER(Process)]
    kernel.WaitForSingleObject.argtypes = [w.HANDLE, w.DWORD]
    kernel.GetExitCodeProcess.argtypes = [w.HANDLE, ct.POINTER(w.DWORD)]
    kernel.CloseHandle.argtypes = [w.HANDLE]
    # The worker must inherit this desktop. No call to SwitchDesktop or input injection.
    handle = user.CreateDesktopW(name, None, None, 0, 0x01ff, None)
    if not handle:
        raise ct.WinError(ct.get_last_error())
    try:
        info = Startup(cb=ct.sizeof(Startup), desktop=name, flags=1, show=0)
        proc = Process()
        command = [sys.executable, '-I', '-B', __file__, '--worker', folder.name, name, *args]
        cmd = ct.create_unicode_buffer(subprocess.list2cmdline(command))
        if not kernel.CreateProcessW(sys.executable, cmd, None, None, False, subprocess.CREATE_NO_WINDOW,
                                     None, str(ROOT), ct.byref(info), ct.byref(proc)):
            raise ct.WinError(ct.get_last_error())
        kernel.CloseHandle(proc.thread)
        try:
            code = w.DWORD()
            if (kernel.WaitForSingleObject(proc.process, 0xffffffff) != 0
                    or not kernel.GetExitCodeProcess(proc.process, ct.byref(code))):
                raise ct.WinError(ct.get_last_error())
            return code.value
        finally:
            kernel.CloseHandle(proc.process)
    finally:
        user.CloseDesktop(handle)


def worker(key, name, args):
    folder = (BASE / key).resolve(strict=True)
    if folder.parent != BASE or not key.startswith('private-desktop-') or not name.startswith('ZanMindQA'):
        raise RuntimeError('Invalid private desktop request')
    if desktop_name() != name:
        raise RuntimeError('Refusing to run desktop tests on another desktop')
    with (folder / 'stdout.log').open('xb') as out, (folder / 'stderr.log').open('xb') as err:
        child = subprocess.Popen(args, cwd=ROOT, stdin=subprocess.DEVNULL, stdout=out, stderr=err,
                                 creationflags=subprocess.CREATE_NO_WINDOW)
        result = {'desktop': name, 'worker': os.getpid(), 'pid': child.pid, 'exit': child.wait()}
    (folder / 'result.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    return result['exit']


def main():
    if os.name != 'nt':
        raise SystemExit('Requires an interactive Windows session')
    if sys.argv[1:2] == ['--worker']:
        return worker(sys.argv[2], sys.argv[3], sys.argv[4:])
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('script', type=Path, help='Python or PowerShell test script')
    parser.add_argument('args', nargs=argparse.REMAINDER)
    opts = parser.parse_args()
    script = opts.script.resolve(strict=True)
    if not script.is_relative_to(ROOT) or not script.is_file():
        parser.error('Expected a script in this checkout')
    if script.suffix == '.py':
        command = [sys.executable, '-B', str(script)]
    elif script.suffix == '.ps1' and shutil.which('pwsh'):
        command = [shutil.which('pwsh'), '-NoProfile', '-NonInteractive', '-File', str(script)]
    else:
        parser.error('Expected a .py script or a .ps1 script with pwsh installed')
    name = 'ZanMindQA' + uuid.uuid4().hex
    BASE.mkdir(parents=True, exist_ok=True)
    folder = Path(tempfile.mkdtemp(dir=BASE, prefix='private-desktop-'))
    print(folder, flush=True)
    code = launch(folder, name, [*command, *opts.args])
    result = json.loads((folder / 'result.json').read_bytes())
    if result['desktop'] != name or result['exit'] & 0xffffffff != code:
        raise RuntimeError('Inconsistent desktop worker receipt')
    print('Exit', code, flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())

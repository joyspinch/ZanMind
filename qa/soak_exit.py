"""Observe exit codes of live Windows soak processes independently of their test drivers."""
import argparse
from contextlib import ExitStack
import ctypes as ct
from ctypes import wintypes as win
from datetime import datetime
import json
import os
from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import ProcessEntry32W
from soak_progress import inspect, portable_progress, require


def observe(processes, log):
    """Pin handles before waiting. A recycled PID can never supply a later exit code."""
    k = ct.WinDLL('kernel32', use_last_error=True)
    k.OpenProcess.argtypes = [win.DWORD, win.BOOL, win.DWORD]
    k.OpenProcess.restype = win.HANDLE
    k.CloseHandle.argtypes = [win.HANDLE]
    k.QueryFullProcessImageNameW.argtypes = [win.HANDLE, win.DWORD, win.LPWSTR, ct.POINTER(win.DWORD)]
    k.GetProcessTimes.argtypes = [win.HANDLE] + [ct.POINTER(ct.c_uint64)] * 4
    k.GetExitCodeProcess.argtypes = [win.HANDLE, ct.POINTER(win.DWORD)]
    k.WaitForMultipleObjects.argtypes = [win.DWORD, ct.POINTER(win.HANDLE), win.BOOL, win.DWORD]
    k.WaitForMultipleObjects.restype = win.DWORD
    k.CreateToolhelp32Snapshot.argtypes = [win.DWORD, win.DWORD]
    k.CreateToolhelp32Snapshot.restype = win.HANDLE
    for func in (k.Process32FirstW, k.Process32NextW):
        func.argtypes = [win.HANDLE, ct.POINTER(ProcessEntry32W)]

    def ok(value):
        if not value:
            raise ct.WinError(ct.get_last_error())
        return value

    def times(handle):
        fields = [ct.c_uint64() for _ in range(4)]
        ok(k.GetProcessTimes(handle, *(ct.byref(field) for field in fields)))
        return [field.value for field in fields]

    def record(**event):
        log.write(json.dumps(dict(observed=datetime.now().astimezone().isoformat(), **event)) + '\n')
        log.flush()
        os.fsync(log.fileno())

    with ExitStack() as held:
        handles, rows = {}, {}
        require(0 < len(processes) <= 64 and len({p[0] for p in processes.values()}) == len(processes),
                'Missing or duplicate process')
        for role, (pid, image, driver) in processes.items():
            handle = ok(k.OpenProcess(0x101000, False, pid))  # SYNCHRONIZE | QUERY_LIMITED_INFORMATION
            held.callback(k.CloseHandle, handle)
            buf, size = ct.create_unicode_buffer(32768), win.DWORD(32768)
            ok(k.QueryFullProcessImageNameW(handle, 0, buf, ct.byref(size)))
            require(Path(buf.value).resolve() == image.resolve(), 'Process image changed')
            created, _, _, _ = times(handle)
            handles[handle] = role
            rows[role] = dict(pid=pid, image=image.name, created_100ns=created, driver=driver)
        snap = k.CreateToolhelp32Snapshot(2, 0)
        ok(snap != win.HANDLE(-1).value)
        parents = {}
        try:
            entry = ProcessEntry32W(dwSize=ct.sizeof(ProcessEntry32W))
            found = k.Process32FirstW(snap, ct.byref(entry))
            while found:
                if entry.th32ProcessID in {r['pid'] for r in rows.values()}:
                    parents[entry.th32ProcessID] = entry.th32ParentProcessID
                found = k.Process32NextW(snap, ct.byref(entry))
        finally:
            k.CloseHandle(snap)
        for row in rows.values():
            if row['driver']:
                driver = rows[row['driver']]
                require(parents.get(row['pid']) == driver['pid'] and driver['created_100ns'] <= row['created_100ns'],
                        'Process does not belong to the expected driver')
        record(observer=os.getpid(), processes=rows)
        while handles:
            pending = (win.HANDLE * len(handles))(*handles)
            index = k.WaitForMultipleObjects(len(handles), pending, False, 0xffffffff)
            ok(index < len(handles))
            handle = pending[index]
            role = handles.pop(handle)
            code = win.DWORD()
            ok(k.GetExitCodeProcess(handle, ct.byref(code)))
            created, ended, kernel, user = times(handle)
            require(created == rows[role]['created_100ns'] and ended >= created, 'Invalid process times')
            record(role=role, pid=rows[role]['pid'], exit_code=code.value, exit_100ns=ended,
                   kernel_100ns=kernel, user_100ns=user)
        record(all_exits_observed=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, required=True)
    parser.add_argument('--interaction', type=Path, required=True)
    parser.add_argument('--portable', type=Path, required=True)
    parser.add_argument('--drivers', type=int, nargs=2, required=True, metavar=('INTERACTION', 'PORTABLE'))
    parser.add_argument('--log', type=Path, required=True)
    args = parser.parse_args()
    state = inspect(args.interaction, args.exe)['checkpoint']
    portable = portable_progress(args.portable, state['sha256'])
    tasks = {'interaction': (state['pid'], args.exe, 'interaction_driver'),
             'interaction_driver': (args.drivers[0], Path(sys.executable), None),
             'portable_driver': (args.drivers[1], Path(sys.executable), None)}
    for backend, row in portable.items():
        tasks[backend] = (row['pid'], args.portable / 'portable/ZanMind.exe', 'portable_driver')
    with args.log.open('x', encoding='utf-8') as output:
        observe(tasks, output)

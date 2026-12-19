"""Observe the packaged Windows program without UiDriver or input on the user's desktop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing
import json
import os
from pathlib import Path
import sys
import tempfile
import zipfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from desktop_soak import OUTPUT, Sampler, fixture, publish_checkpoint, timestamp
from idle_cpu import digest, sample, window, window_api
from test_ai import desktop_process
from verify_delivery import load, require, verified
from windows_desktop import desktop_name


def observe(exe, folder, backend, seconds, expected):
    profile = folder / 'ZanMind'
    profile.mkdir(parents=True)
    doc = fixture(profile)
    original = digest(doc)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for k in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME'):
        env[k] = str(folder)
    env['ZANMIND_LANG'] = 'en'
    if backend == 'cpu':
        env['ZAN_GUI_BACKEND'] = 'cpu'
    user = window_api()
    require(digest(exe) == expected, 'Program changed before launch')
    with desktop_process([exe, doc], env, folder) as proc, closing(Sampler(proc.pid)) as sampler, (
            folder / 'samples.jsonl').open('x', encoding='utf-8') as stream:
        require(not sampler.exited(5000), 'Early exit')
        handle = window(user, proc.pid)
        start = timestamp()
        first = last = sample(sampler)
        count = 0
        gaps = 0
        maximum = 0
        checkpoint = 0
        while True:
            require(proc.poll() is None and window(user, proc.pid) == handle, 'Window disappeared or changed')
            row = sample(sampler) if count else first
            elapsed = row['wall'] - first['wall']
            gap = row['wall'] - last['wall']
            maximum = max(gap, maximum)
            gaps += int(gap > 5)
            stream.write(json.dumps(row) + '\n')
            count += 1
            last = row
            require(row['private_mib'] <= 1536 and row['handles'] <= 8000, 'Resource safety limit exceeded')
            if elapsed >= checkpoint or elapsed >= seconds:
                stream.flush()
                state = dict(start=start, timestamp=timestamp(), backend=backend, pid=proc.pid, hwnd=handle,
                             sha256=expected, input_sha256=original, requested=seconds, samples=count,
                             elapsed=elapsed, gaps=gaps, max_gap=maximum, first=first, latest=row)
                publish_checkpoint(folder, state)
                checkpoint = elapsed + 30
            if elapsed >= seconds:
                break
            require(not sampler.exited(max(50, min(2000, int((seconds-elapsed)*1000)))), 'Unexpected exit')
        require(proc.poll() is None and window(user, proc.pid) == handle
                and user.PostMessageW(handle, 0x10, 0, 0), 'Could not close the test window')
        proc.wait(timeout=15)
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    require(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception'))
            and digest(doc) == original and digest(exe) == expected, 'Invalid exit, program or document')
    state['samples_sha256'] = digest(folder / 'samples.jsonl')
    return state


def run(release, seconds):
    require(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py')
    require(30 <= seconds <= 604800, 'Use 30 seconds to seven days')
    info = load(release / 'release.json')
    name, = [n for n in info['packages'] if n.endswith('.zip')]
    require(Path(name).name == name, 'Invalid package name')
    package = release / name
    checksum = info['packages'][name]
    verified(package, checksum)
    base = Path(tempfile.mkdtemp(dir=OUTPUT, prefix='portable-idle-'))
    print(base, flush=True)
    app = base / 'portable'
    app.mkdir()
    with zipfile.ZipFile(package) as archive:
        require(sorted(archive.namelist()) == ['PRIVACY.md', 'README.md', 'ZanMind.exe'],
                'Expected default offline portable release')
        for entry in archive.namelist():
            (app / entry).write_bytes(archive.read(entry))
    exe = app / 'ZanMind.exe'
    require(digest(exe) == info['testedExe'] and all(digest(app / n) == info['inputs'][n]
            for n in ('README.md', 'PRIVACY.md')), 'Portable payload mismatch')
    report = dict(mode='unscripted', sha256=info['testedExe'], package_sha256=checksum,
                  requested=seconds, cases={}, failures={})
    with ThreadPoolExecutor(max_workers=2) as pool:
        tasks = {b: pool.submit(observe, exe, base / b, b, seconds, info['testedExe']) for b in ('default', 'cpu')}
        for backend, task in tasks.items():
            try:
                report['cases'][backend] = task.result()
            except Exception as error:
                report['failures'][backend] = repr(error)
    report['final_sha256'] = digest(exe)
    report['complete'] = (not report['failures'] and all(r['gaps'] == 0 for r in report['cases'].values())
                          and report['final_sha256'] == report['sha256'] and digest(package) == checksum)
    (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Sampling complete', report['complete'], report['failures'])
    return int(not report['complete'])


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--release', type=Path, required=True)
    parser.add_argument('--seconds', type=int, default=30)
    args = parser.parse_args()
    sys.exit(run(args.release.resolve(strict=True), args.seconds))

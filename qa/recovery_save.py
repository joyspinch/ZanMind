"""Repeat autosave, Save, redraw and quit on a private desktop."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time
import zipfile


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
from save_identity import check, digest
from test_recovery import archive, click, desktop_process, lock_path, read_root, wait_for
from windows_desktop import desktop_name


def check_edit(path):
    root = read_root(path)
    check(root['title'] == 'Normal save'
          and root['children']['attached'][0]['markers'] == [{'markerId': 'task-50'}], 'Lost edit')


def alter_draft(draft, mode):
    initial = draft.stat()
    if mode == 'replace':
        other = draft.with_suffix('.external')
        archive(other, 'External edit', marker='task-75')
        padding = initial.st_size - other.stat().st_size
        check(0 <= padding <= 65535, 'Cannot match draft size')
        with zipfile.ZipFile(other, 'a') as book:
            book.comment = b' ' * padding
        os.utime(other, ns=(initial.st_atime_ns, initial.st_mtime_ns))
        other.replace(draft)
    elif mode == 'touch':
        os.utime(draft, ns=(initial.st_atime_ns, initial.st_mtime_ns + 120_000_000_000))
    else:
        raise ValueError('Unexpected draft mutation')
    after = draft.stat()
    check(initial.st_size == after.st_size and (initial.st_mtime_ns == after.st_mtime_ns) == (mode == 'replace'),
          'Incorrect draft change')
    return dict(mode=mode, name=draft.name, before_ns=initial.st_mtime_ns, after_ns=after.st_mtime_ns,
                retained=digest(draft))


def run(exe, base, backend, round_id, *, mutation=None, launch=desktop_process):
    folder = base / f'{backend}-{round_id:03}'
    folder.mkdir()
    doc = folder / 'ordinary.xmind'
    before = archive(doc, 'Normal save')
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for key in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
    if backend == 'cpu':
        env['ZAN_GUI_BACKEND'] = backend
    steps = (['wait 2200', 'redraw full'] + click('BtnBoard', 'Board1Item0Right', 'BoardClose')
             + ['wait 6200', 'dump tree ready.json', 'wait 1600'] + click('Save') + ['wait 1800', 'quit', ''])
    script.write_text('\n'.join(steps), encoding='utf-8')
    drafts = folder / 'ZanMind/recovery'
    start = time.monotonic()
    with launch([str(exe), str(doc)], env, folder) as proc:
        wait_for(proc, lambda: (folder / 'ready.json').exists())
        draft, = drafts.glob('*.xmind')
        check(lock_path(draft).exists() and doc.read_bytes() == before, 'Missing live draft or premature save')
        copy = folder / 'draft-before-save.xmind'
        copy.write_bytes(draft.read_bytes())
        check_edit(copy)
        if mutation:
            evidence = alter_draft(draft, mutation)
        proc.wait(timeout=max(1, 35 - (time.monotonic() - start)))
    elapsed = time.monotonic() - start
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')),
          f'Runtime failure {proc.returncode}, {errors[:300]}')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    check(events[-6:] == ['clickid @Save (retained)', 'wait 350', 'redraw full', 'wait 1800', 'quit',
                          'DONE pass=0 fail=0 command_errors=0'], 'Incomplete Save, redraw or quit')
    check_edit(doc)
    record = dict(draft=digest(copy), saved=digest(doc), elapsed=round(elapsed, 3))
    check(not list(folder.glob('.zanmind-*.tmp')), 'Leftover temp file')
    if mutation:
        check(set(drafts.iterdir()) == {draft, lock_path(draft)} and digest(draft) == evidence['retained']
              and draft.stat().st_mtime_ns == evidence['after_ns'], 'Changed external file')
        record.update(evidence)
    else:
        check(not list(drafts.iterdir()), 'Leftover draft or lock')
    return record


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'build/ZanMind.exe')
    parser.add_argument('--rounds', type=int, default=12)
    parser.add_argument('--mutation', choices=('replace', 'touch'),
                        help='Change the live draft from another process before Save')
    args = parser.parse_args()
    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Requires qa/windows_desktop.py')
    check(1 <= args.rounds <= 1000, 'Expected 1..1000 rounds')
    exe = args.exe.resolve(strict=True)
    base = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix=f'recovery-{args.mutation or "save"}-'))
    print(base, flush=True)
    report = dict(sha256=digest(exe), rounds=args.rounds, cases={}, failures={}, passed=False)
    path = base / 'report.json'
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(args.rounds):
            jobs = {f'{mode}-{i:03}': pool.submit(run, exe, base, mode, i, mutation=args.mutation)
                    for mode in ('default', 'cpu')}
            for case, job in jobs.items():
                try:
                    report['cases'][case] = job.result()
                except (OSError, ValueError, RuntimeError, AssertionError, subprocess.TimeoutExpired) as error:
                    report['failures'][case] = str(error)
                    print(case, error, flush=True)
            path.write_text(json.dumps(report, indent=2), encoding='utf-8')
            if report['failures']:
                break
    report['final_sha256'] = digest(exe)
    report['passed'] = (report['sha256'] == report['final_sha256'] and not report['failures']
                        and len(report['cases']) == 2 * args.rounds)
    path.write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('Completed', len(report['cases']), 'passed', report['passed'])
    return int(not report['passed'])


if __name__ == '__main__':
    sys.exit(main())

"""Interrupt a disposable Windows updater after replacement and check recovery."""
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from windows_desktop import BASE, desktop_name
from save_identity import check
from recovery_startup import run as startup

NAMES = ('ZanMind.exe', 'README.md', 'PRIVACY.md', 'portable.version')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def inventory(folder):
    return {name: sha(folder / name) for name in NAMES}


def main(work):
    check(desktop_name().startswith('ZanMindQA') and work.parent == BASE
          and work.name.startswith('portable-stop-'), 'Use the private portable update fixture')
    app, feed = work / 'installed', work / 'offline'
    tool = app / 'ZanMindUpdate.exe'
    pending = app / '_appupdate'
    original = inventory(app)
    target = inventory(work / 'next')
    check(not pending.exists() and not (app / '_backup').exists() and original['ZanMind.exe'] != target['ZanMind.exe'],
          'Expected unused fixture with two different builds')
    report = dict(test_version=(work / 'next/portable.version').read_text(), old=original, target=target,
                  updater=sha(tool), public_key=sha(work / 'public.pem'), manifest=sha(feed / 'manifest.json'),
                  package=sha(feed / 'release.zip'), events=[], passed=False)
    cmd = [str(tool), '--apply', str(feed)]

    def step(label, code):
        with (work / f'{label}.log').open('xb') as log:
            result = subprocess.run(cmd, cwd=app, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                                    timeout=90, creationflags=subprocess.CREATE_NO_WINDOW)
        report['events'].append(dict(step=label, exit=result.returncode))
        check(result.returncode == code, f'{label}: expected {code}, got {result.returncode}')

    def launch(label, expected):
        check(inventory(app) == expected, f'Wrong application before {label}')
        draft = startup(app / 'ZanMind.exe', work / label, 'default', 0)
        check(inventory(app) == expected, f'Changed application after {label}')
        report[label] = dict(exe=expected['ZanMind.exe'], draft=draft)

    try:
        exe = app / 'ZanMind.exe'
        initial = exe.stat().st_ino
        with (work / 'interrupted.log').open('xb') as log, subprocess.Popen(
                cmd, cwd=app, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                creationflags=subprocess.CREATE_NO_WINDOW) as proc:
            try:
                deadline = time.monotonic() + 60
                while proc.poll() is None and time.monotonic() < deadline:
                    if (pending / 'phase').exists():
                        break
                    time.sleep(.002)
                while proc.poll() is None and time.monotonic() < deadline:
                    if exe.stat().st_ino != initial:
                        proc.kill()
                        proc.wait(timeout=10)
                        break
                else:
                    raise ValueError('Did not observe publication before process exit')
            finally:
                if proc.poll() is None:
                    proc.kill()
                    proc.wait(timeout=10)
        report['events'].append(dict(step='interrupted', pid=proc.pid, exit=proc.returncode))
        report['mixed'] = inventory(app)
        check(proc.returncode != 0 and report['mixed']['ZanMind.exe'] == target['ZanMind.exe']
              and report['mixed']['portable.version'] == original['portable.version'],
              'Did not interrupt a partial installation')
        phase = pending / 'phase'
        journal = pending / 'journal'
        check(phase.read_text().startswith('3:publishing:4:'), 'Expected publishing transaction')
        (work / 'phase.txt').write_bytes(phase.read_bytes())
        (work / 'journal.json').write_bytes(journal.read_bytes())
        # A held third destination forces a failed retry after the interrupted
        # installation has been recovered. The entire old set must be restored.
        with (app / 'PRIVACY.md').open('rb'):
            step('busy', 7)
        report['rolled_back'] = inventory(app)
        check(report['rolled_back'] == original and not pending.exists(), 'Incomplete rollback')
        launch('rollback_start', original)
        step('retry', 0)
        report['installed'] = inventory(app)
        report['backup'] = inventory(app / '_backup')
        check(report['installed'] == target and report['backup'] == original and not pending.exists(),
              'Retry failed to preserve original backup')
        launch('retry_start', target)
        step('replay', 6)
        check(inventory(app) == target and inventory(app / '_backup') == original and not pending.exists()
              and sha(tool) == report['updater'] and sha(feed / 'release.zip') == report['package']
              and sha(feed / 'manifest.json') == report['manifest'], 'Files changed after replay')
        report['passed'] = True
        print('PASS interrupted publication, rollback, retry, backup and replay')
    finally:
        (work / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')


if __name__ == '__main__':
    main(Path(sys.argv[1]).resolve(strict=True))

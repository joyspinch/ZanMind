"""Repeat cold startup with a synthetic crash draft. Do not edit the original profile."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
from uuid import uuid4

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from test_ai import EXE, OUTPUT, desktop_process
from test_recovery import archive


def run(exe, root, backend, i):
    folder = root / f'{backend}-{i:03}'
    drafts = folder / 'ZanMind/recovery'
    drafts.mkdir(parents=True)
    draft = drafts / f'9800000000000-{uuid4()}.xmind'
    content = archive(draft, 'Cannot serialize', invalid_manifest=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for key in ('HOME', 'LOCALAPPDATA', 'APPDATA', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    script.write_text('wait 2200\nredraw full\ndump tree offer.json\nclickid RecoveryLater\n'
                      'wait 350\nredraw full\ndump tree dismissed.json\nquit\n')
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
    if backend != 'default':
        env['ZAN_GUI_BACKEND'] = backend
    with desktop_process([str(exe)], env, folder) as proc:
        proc.wait(timeout=15)
    log = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    if proc.returncode or any(msg in log for msg in ('guard (', 'Unhandled exception', 'fatal (')):
        raise RuntimeError(f'exit={proc.returncode}, {log[:500]}')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    if (not events or events[-1] != 'DONE pass=0 fail=0 command_errors=0'
            or not any(event.startswith('clickid @RecoveryLater ') for event in events)):
        raise RuntimeError('Incomplete UI run')
    for stage, expected in [('offer', True), ('dismissed', False)]:
        targets = json.loads((folder / (stage + '.json')).read_bytes())['inputTargets']
        active = sorted(t['name'] for t in targets if t['name'].startswith('Recovery')
                        and t['visible'] and t['enabled'])
        if active != (['RecoveryLater', 'RecoveryRestore'] if expected else []):
            raise RuntimeError(f'Unexpected recovery dialog in {stage}')
    if list(drafts.glob('*.xmind')) != [draft] or draft.read_bytes() != content:
        raise RuntimeError('Draft changed')
    return {'name': draft.name, 'sha256': hashlib.sha256(content).hexdigest()}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=EXE)
    parser.add_argument('--rounds', type=int, default=10)
    parser.add_argument('--backend', choices=['default', 'cpu', 'both'], default='both')
    args = parser.parse_args()
    if os.name != 'nt' or not 1 <= args.rounds <= 1000:
        parser.error('Requires Windows and 1..1000 rounds')
    exe = args.exe.resolve(strict=True)
    OUTPUT.mkdir(parents=True, exist_ok=True)
    root = Path(tempfile.mkdtemp(prefix='recovery-cold-', dir=OUTPUT))
    print(root, flush=True)
    modes = ['default', 'cpu'] if args.backend == 'both' else [args.backend]
    result = dict(exe=str(exe), sha256=hashlib.sha256(exe.read_bytes()).hexdigest(),
                  rounds=args.rounds, passed={k: 0 for k in modes}, drafts={}, failures=[], complete=False)
    report = root / 'report.json'
    for i in range(args.rounds):
        for backend in modes:
            try:
                result['drafts'][f'{backend}-{i:03}'] = run(exe, root, backend, i)
                result['passed'][backend] += 1
            except (OSError, ValueError, RuntimeError, subprocess.TimeoutExpired, KeyError) as error:
                result['failures'].append(dict(backend=backend, round=i, error=str(error)))
                print(result['failures'][-1], flush=True)
            report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    result['final_sha256'] = hashlib.sha256(exe.read_bytes()).hexdigest()
    result['complete'] = True
    result['ok'] = (result['sha256'] == result['final_sha256'] and not result['failures']
                    and all(count == args.rounds for count in result['passed'].values()))
    report.write_text(json.dumps(result, indent=2), encoding='utf-8')
    print(result['passed'], flush=True)
    return int(not result['ok'])


if __name__ == '__main__':
    sys.exit(main())

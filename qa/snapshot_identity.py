"""Preserve user replacements during snapshot deletion and automatic retention."""
import argparse
import json
import os
from pathlib import Path
import sys
import tempfile


ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT / 'qa'), str(ROOT / 'scripts')]
from save_identity import check, digest
from test_recovery import archive, click, desktop_process, wait_for
from windows_desktop import desktop_name


def exercise(exe, mode):
    folder = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix=f'snapshot-{mode}-'))
    print(folder, flush=True)
    doc = folder / 'working.xmind'
    source = archive(doc, 'Source')
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZANMIND_', 'ZAN_'))}
    for key in ('LOCALAPPDATA', 'APPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT'):
        env[key] = str(folder)
    script = folder / 'steps.txt'
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG='en')
    steps = ['wait 2600', 'redraw full'] + click('BtnSnapshots', 'SnapshotTake')
    steps += ['dump tree ready.json', 'wait 1800']
    if mode == 'expire':
        steps += click(*(['SnapshotTake'] * 21))
    elif mode == 'restore':
        steps += click('SnapshotRestore0')
    else:
        steps += click('SnapshotDelete0')
    steps += ['dump tree after.json', 'quit', '']
    script.write_text('\n'.join(steps), encoding='utf-8')
    index = folder / 'ZanMind/snapshots/index.json'
    exe_hash = digest(exe)
    with desktop_process([str(exe), str(doc)], env, folder) as proc:
        wait_for(proc, lambda: (folder / 'ready.json').exists())
        item, = json.loads(index.read_bytes())
        path = index.parent / (item['id'] + '.xmind')
        original_hash = digest(path)
        (folder / 'before.xmind').write_bytes(path.read_bytes())
        replacement = archive(folder / 'replacement.xmind', 'External edit')
        if mode != 'clean':
            path.write_bytes(replacement)
        proc.wait(timeout=35)
    errors = (folder / 'diagnostics.log').read_text(encoding='utf-8', errors='replace')
    check(proc.returncode == 0 and not any(s in errors for s in ('guard (', 'fatal (', 'Unhandled exception')),
          'Runtime failure')
    events = (folder / 'results.log').read_text(encoding='utf-8').splitlines()
    check(events[-2:] == ['quit', 'DONE pass=0 fail=0 command_errors=0'], 'Incomplete UI run')
    check(doc.read_bytes() == source and exe_hash == digest(exe), 'Program or source changed')
    records = json.loads(index.read_bytes())
    buttons = {c['name'] for c in json.loads((folder / 'after.json').read_bytes())['inputTargets']
               if c['visible'] and c['enabled']}
    report = dict(exe=exe_hash, mode=mode, original=original_hash, records=len(records),
                  retained=item in records, exists=path.exists(), panel='SnapshotTake' in buttons)
    (folder / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    check(report['panel'], 'Snapshot dialog closed on a replaced archive')
    if mode == 'clean':
        check(not records and not path.exists(), 'Failed to remove unchanged snapshot')
    else:
        check(item in records and path.exists() and path.read_bytes() == replacement,
              'Replaced archive or index record removed')
        check(len(records) == (21 if mode == 'expire' else 1), 'Unexpected retention count')
    check(item.get('archiveSha256', '').lower() == original_hash, 'Missing snapshot identity')
    print('PASS', mode, flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--exe', type=Path, default=ROOT / 'build/ZanMind.exe')
    args = parser.parse_args()
    check(os.name == 'nt' and desktop_name().startswith('ZanMindQA'), 'Use qa/windows_desktop.py')
    failed = []
    for mode in ('delete', 'restore', 'expire', 'clean'):
        try:
            exercise(args.exe.resolve(strict=True), mode)
        except ValueError as error:
            print('FAIL', mode, error, flush=True)
            failed.append(mode)
    sys.exit(int(bool(failed)))

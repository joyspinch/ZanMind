"""Run local AppUpdate fixtures in separate processes sharing a disposable runtime cache."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile
from threading import Barrier
import time

ROOT = Path(__file__).resolve().parents[1]
CASES = ('app_update', 'app_update_persistence')


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def exercise(compiler, tests, group, name, barrier, checked):
    folder = group / name
    folder.mkdir()
    (folder / '_scratch').mkdir()
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZAN_', 'ZANMIND_'))}
    env.update(ZAN_RUNTIME_CACHE_DIR=str(group / 'runtime'), ZAN_CACHE_DIR=str(group / 'cache'),
               TMP=str(folder), TEMP=str(folder), LOCALAPPDATA=str(folder))
    source = tests / (name + '.zan')
    expected = source.with_suffix('.out')
    exe = folder / (name + '.exe')
    command = [str(compiler), str(source), '--auto-stdlib', '--pkg-dir', str(compiler.parents[1] / 'packages'),
               *(['--checked'] if checked else []), '--strict-runtime', '-v', '-o', str(exe)]
    result = dict(source=sha(source), expected=sha(expected), command=command, passed=False)
    barrier.wait(timeout=15)
    result['start'] = time.monotonic()
    with (folder / 'compile.log').open('xb') as log:
        proc = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log,
                              stderr=subprocess.STDOUT, timeout=240)
    result.update(compile=proc.returncode, end=time.monotonic(), compile_sha256=sha(folder / 'compile.log'))
    if proc.returncode == 0:
        result['program'] = sha(exe)
        with (folder / 'output.log').open('xb') as log:
            run = subprocess.run([exe], cwd=folder, env=env, stdin=subprocess.DEVNULL, stdout=log,
                                 stderr=subprocess.STDOUT, timeout=120)
        result.update(exit=run.returncode, output=sha(folder / 'output.log'))
        result['passed'] = (run.returncode == 0 and sha(exe) == result['program'] and
                            (folder / 'output.log').read_bytes().splitlines() == expected.read_bytes().splitlines()
                            and sha(source) == result['source'] and sha(expected) == result['expected'])
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--tests', type=Path, default=ROOT.parent / 'zan-packages-split/zan-appupdate/tests/conformance')
    parser.add_argument('--rounds', type=int, default=3)
    parser.add_argument('--checked', action='store_true', help='Also check arithmetic overflow at runtime')
    args = parser.parse_args()
    if os.name != 'nt' or not 1 <= args.rounds <= 10:
        parser.error('Windows and 1..10 rounds required')
    sdk, tests = args.sdk.resolve(strict=True), args.tests.resolve(strict=True)
    compiler = sdk / 'toolchain/zanc.exe'
    manifest = sdk / 'sdk-bootstrap-candidate.json'
    identity = {item['path']: item['sha256'] for item in json.loads(manifest.read_bytes())['files']}
    if sha(compiler) != identity['toolchain/zanc.exe']:
        parser.error('Compiler differs from candidate')
    base = Path(tempfile.mkdtemp(dir=ROOT / 'build/test_artifacts', prefix='parallel-sdk-'))
    print(base, flush=True)
    report = dict(compiler=sha(compiler), manifest=sha(manifest), rounds=args.rounds, groups={}, passed=False,
                  checked=args.checked)
    path = base / 'report.json'
    with ThreadPoolExecutor(max_workers=2) as pool:
        for i in range(args.rounds):
            group = base / f'cold-{i:02}'
            for sub in ('runtime', 'cache'):
                (group / sub).mkdir(parents=True)
            barrier = Barrier(2)
            tasks = {n: pool.submit(exercise, compiler, tests, group, n, barrier, args.checked) for n in CASES}
            rows = report['groups'][group.name] = {}
            for name, task in tasks.items():
                try:
                    rows[name] = task.result()
                except Exception as exc:
                    rows[name] = dict(passed=False, error=repr(exc))
                print(group.name, name, rows[name]['passed'], flush=True)
            path.write_text(json.dumps(report, indent=2))
            if not all(r['passed'] for r in rows.values()):
                break
    report['passed'] = (sha(compiler) == report['compiler'] and sha(manifest) == report['manifest']
                        and len(report['groups']) == args.rounds
                        and all(all(r['passed'] for r in g.values()) and
                                max(r['start'] for r in g.values()) < min(r['end'] for r in g.values())
                                for g in report['groups'].values()))
    path.write_text(json.dumps(report, indent=2))
    return int(not report['passed'])


if __name__ == '__main__':
    raise SystemExit(main())

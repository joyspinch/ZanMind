"""Compare Linux object code from the SDK compiler and its self-hosted third generation."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
import build_linux
from verify_delivery import load, require, sdk_evidence, sha


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True, help='Candidate archive')
    parser.add_argument('--bootstrap', type=Path, required=True)
    parser.add_argument('--build', type=Path, required=True, help='Auto-renderer Linux build directory')
    opts = parser.parse_args()
    summary, files = sdk_evidence(opts.sdk, opts.bootstrap)
    build = opts.build.resolve(strict=True)
    meta = load(build / 'build.json')
    root = Path(meta['sdk']['root']).resolve(strict=True)
    layout, default, src, icons = build_linux.resolve_sdk(root)
    require(layout == 'candidate' and meta['renderer'] == 'auto'
            and sha(root / 'sdk-bootstrap-candidate.json') == summary['manifest']
            and meta['sdk']['manifest_sha256'] == summary['manifest']
            and sha(default) == summary['compiler']
            and sha(icons) == files[icons.relative_to(root).as_posix()], 'Different SDK inputs')
    compiler = (opts.bootstrap / 'gen3.exe').resolve(strict=True)
    expected = meta['linked_inputs']['ZanMind.o']
    require(sha(build / 'ZanMind.o') == expected, 'Original object changed')
    output = Path(tempfile.mkdtemp(prefix='bootstrap-codegen-', dir=build.parent))
    print(output, flush=True)
    env = {'SystemRoot': os.environ['SystemRoot'],
           'PATH': os.pathsep.join((str(default.parent), str(Path(os.environ['SystemRoot']) / 'System32'))),
           'ZAN_BUILD_CACHE': '0', 'ZAN_RUNTIME_SRC': str(src / 'runtime'),
           'ZAN_ACCEL_SRC': str(src / 'accel'), 'ZAN_STDLIB_DIR': str(root / 'stdlib')}
    for name in ('ZAN_RUNTIME_CACHE_DIR', 'ZAN_CACHE_DIR', 'TEMP', 'TMP', 'LOCALAPPDATA'):
        path = output / name
        path.mkdir()
        env[name] = str(path)
    before = build_linux.inputs(default, icons)
    require(before == meta['inputs'], 'Application changed since Linux build')
    sources = [name for name in before if name.endswith('.zan')]
    obj = output / 'ZanMind.o'
    args = [str(compiler), *sources, '--auto-stdlib', '--stdlib-path', (root / 'stdlib').as_posix(),
            '--pkg-dir', (root / 'packages').as_posix(), '--target', 'linux-x64', '--publish', '-c',
            '--embed', build_linux.HTML.as_posix() + '=ZanMindApp.html',
            '--embed', icons.as_posix() + '=icons/tabler.json', '-o', obj.as_posix()]
    report = dict(default=summary['compiler'], gen3=sha(compiler), sdk=summary['sdk_zip'],
                  build=sha(build / 'build.json'), expected=expected, argv=args, passed=False)
    try:
        with (output / 'compile.log').open('xb') as log:
            proc = subprocess.run(args, cwd=output, env=env, stdin=subprocess.DEVNULL,
                                  stdout=log, stderr=subprocess.STDOUT, timeout=900)
        report['exit'] = proc.returncode
        proc.check_returncode()
        require(before == build_linux.inputs(default, icons) and report['gen3'] == sha(compiler),
                'Compiler or application changed during comparison')
        report['actual'] = sha(obj)
        require(report['actual'] == expected, 'Different Linux object code')
        report['passed'] = True
        print('PASS', expected)
    finally:
        (output / 'report.json').write_text(json.dumps(report, indent=2) + '\n', encoding='utf-8')


if __name__ == '__main__':
    main()

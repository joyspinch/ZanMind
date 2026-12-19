"""Validate two local Linux packages, then launch the verified upgrade payload in Xvfb."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from linux_delivery import CJK_FONTS

ROOT = Path(__file__).resolve().parents[1]
BASE = ROOT / 'build/linux-delivery'


def sha(path):
    with path.open('rb') as data:
        return hashlib.file_digest(data, 'sha256').hexdigest()


def load_report(directory, prefix):
    if directory.parent != BASE or not directory.name.startswith(prefix):
        raise RuntimeError('Unexpected test directory')
    report = json.loads((directory / 'report.json').read_text(encoding='utf-8'))
    if report['result'] != 'PASS' or report['failures']:
        raise RuntimeError(f'Acceptance failed in {directory}')
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--previous-source', type=Path, required=True)
    parser.add_argument('--source', type=Path, required=True)
    parser.add_argument('--sdk-root', type=Path, required=True)
    parser.add_argument('--require-cjk-recommendation', action='store_true')
    args = parser.parse_args()
    if sys.platform != 'linux' or os.geteuid() == 0:
        parser.error('Run from a non-root Linux account')
    exe = args.source.resolve(strict=True)
    sdk = args.sdk_root.resolve(strict=True)
    expected = sha(exe)
    python = [sys.executable, '-I', '-B']
    BASE.mkdir(exist_ok=True, parents=True)
    evidence = Path(tempfile.mkdtemp(dir=BASE, prefix='accept-'))
    print(evidence, flush=True)
    result = {'result': 'FAIL', 'sha256': expected, 'sdk': (sdk / 'VERSION').read_text().strip(),
              'app': (ROOT / 'VERSION').read_text().strip(), 'environment': 'isolated dpkg and Xvfb'}

    def run(name, args):
        p = subprocess.run(args, cwd=ROOT, text=True, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                           stdin=subprocess.DEVNULL, timeout=600)
        (evidence / (name+'.log')).write_text(p.stdout)
        print(p.stdout, flush=True)
        p.check_returncode()
        return p.stdout.splitlines()

    try:
        output = run('lifecycle', ['unshare', '-Ur', *python, 'qa/linux_delivery.py', '--sdk-root', sdk,
                                   '--previous-source', args.previous_source.resolve(strict=True), '--source', exe])
        line, = [s for s in output if s.startswith('ELF PASS ')]
        installed = Path(line.removeprefix('ELF PASS ')).parent.resolve()
        state = load_report(installed, 'run-')
        result['lifecycle'] = installed.name
        package = state['packages']['upgrade']
        deb = installed / package['deb']
        if deb.parent != installed or package['version'] != result['app'] or sha(deb) != package['sha256']:
            raise RuntimeError('Wrong Debian package or checksum')
        result.update(deb=deb.name, deb_sha256=package['sha256'])
        fields = run('fonts', ['dpkg-deb', '--field', deb, 'Recommends'])
        result['font_recommendation'] = '\n'.join(fields).strip() or None
        if (result['font_recommendation'] != state['font_recommendation']
                or (args.require_cjk_recommendation and result['font_recommendation'] != CJK_FONTS)):
            raise RuntimeError('Missing or incorrect Debian font recommendation')
        run('extract', ['dpkg-deb', '--extract', deb, evidence / 'extracted'])
        payload = evidence / 'extracted/usr/bin/ZanMind'
        verified = state['steps']['upgrade']['files']['usr/bin/ZanMind']['sha256']
        if sha(payload) != expected or verified != expected:
            raise RuntimeError('Disagreement between source, installed and extracted ELF')
        lines = run('desktop', [*python, 'qa/linux_smoke.py', '--source', payload])
        folder, = [Path(s).resolve() for s in lines if s.startswith(str(BASE / 'smoke-'))]
        smoke = load_report(folder, 'smoke-')
        if smoke['sha256'] != expected or smoke['backend'] != 'default' or sha(deb) != package['sha256']:
            raise RuntimeError('Desktop result does not match the original package')
        result.update(desktop=folder.name, result='PASS')
    finally:
        (evidence / 'report.json').write_text(json.dumps(result, indent=2, ensure_ascii=False) + '\n')
    print('PASS verified package and Xvfb', evidence / 'report.json')


if __name__ == '__main__':
    main()

"""Run the SDK installer tests against verified scripts in a disposable directory."""
import argparse
from hashlib import sha256
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / 'qa'))
from verify_delivery import load, require, sha, verified


# Some tools write diagnostics directly to stderr between unittest's test name
# and its status. Record the runner's result events independently of that text.
RUN_TESTS = """
import json
from pathlib import Path
import unittest

class Results(unittest.TextTestResult):
    def startTestRun(self):
        self.passed = []

    def addSuccess(self, test):
        super().addSuccess(test)
        self.passed.append(test.id())

tests = unittest.defaultTestLoader.discover('tests', pattern='test_zan*installer.py')
result = unittest.TextTestRunner(verbosity=2, resultclass=Results).run(tests)
Path('outcomes.json').write_text(json.dumps(dict(
    passed=result.passed, ran=result.testsRun,
    skipped=[(test.id(), reason) for test, reason in result.skipped])))
raise SystemExit(int(not result.wasSuccessful()))
"""


def run(args):
    sdk = args.sdk.resolve(strict=True)
    archive = sdk.with_name(sdk.name + '.zip')
    proof = load(args.bootstrap / 'sdk-bootstrap-acceptance.json')
    verified(archive, proof['archive']['sha256'])
    manifest = sdk / 'sdk-bootstrap-candidate.json'
    with zipfile.ZipFile(archive) as package:
        require(package.read(sdk.name + '/' + manifest.name) == manifest.read_bytes(), 'Wrong manifest')
    files = {entry['path']: entry['sha256'] for entry in load(manifest)['files']}
    report = dict(platform=sys.platform, archive=sha(archive), manifest=sha(manifest),
                  scripts={}, tests={}, external_tools={})
    base = Path(tempfile.mkdtemp(prefix='installer-check-', dir=ROOT / 'build/test_artifacts'))
    print(base, flush=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(('ZAN_', 'ZANMIND_'))}
    with tempfile.TemporaryDirectory(prefix='sdk-check-') as temp:
        work = Path(temp)

        def copy(source, relative, group):
            dest = work / relative
            dest.parent.mkdir(exist_ok=True, parents=True)
            data = source.read_bytes()
            digest = sha256(data).hexdigest()
            if group == 'scripts':
                require(files[relative] == digest, f'Unexpected installer {relative}')
            report[group][relative] = digest
            dest.write_bytes(data)

        for prefix in ('', 'mobile_', 'unix_', 'windows_'):
            name = 'zan_' + prefix + 'installer.py'
            copy(sdk / 'scripts' / name, 'scripts/' + name, 'scripts')
            if prefix != 'windows_':
                test = 'test_' + name
                copy(args.tests / test, 'tests/' + test, 'tests')
        if args.apk_shell:
            for name in ('AndroidManifest.xml', 'apksigner.jar'):
                copy(args.apk_shell / name, 'toolchain/apk-shell/' + name, 'external_tools')
        if args.hap_tool:
            env['ZAN_OHOS_HAP_SIGN_TOOL'] = str(args.hap_tool.resolve(strict=True))
            report['external_tools']['hap-sign-tool.jar'] = sha(args.hap_tool)
        if args.msi_release:
            require(sys.platform == 'win32', 'MSI testing requires Windows')
            release = load(args.msi_release / 'release.json')
            report['payload_sdk_manifest'] = release['inputs']['sdk/sdk-bootstrap-candidate.json']
            require(report['payload_sdk_manifest'] == report['manifest'], 'Wrong MSI SDK')
            name, = [n for n in release['packages'] if n.endswith('.zip')]
            require(Path(name).name == name, 'Invalid portable name')
            path = args.msi_release / name
            verified(path, release['packages'][name])
            exe = work / 'ZanMind.exe'
            with zipfile.ZipFile(path) as package:
                exe.write_bytes(package.read('ZanMind.exe'))
            require(sha(exe) == release['testedExe'], 'Wrong test payload')
            report['msi_payload'] = sha(exe)
            env['ZAN_TEST_MSI_EXE'] = str(exe)
            wix = args.wix.resolve(strict=True)
            env['ZAN_WIX'] = str(wix)
            report['external_tools']['wix.exe'] = sha(wix)
        log = base / 'tests.log'
        with log.open('xb') as stream:
            proc = subprocess.run([sys.executable, '-I', '-B', '-c', RUN_TESTS],
                                  cwd=work, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL)
        results = load(work / 'outcomes.json')
        passed = [name.rsplit('.', 1)[1] for name in results['passed']]
        skipped = results['skipped']
        needed = ['test_mobile_receipt_uses_verified_bytes', 'test_requested_signature_must_verify']
        if args.msi_release:
            needed.extend(['test_msi_lifecycle', 'test_transient_sharing_violation_checks_winner_again'])
        if args.apk_shell:
            needed.append('test_real_apksigner_round_trip_and_tampering')
        if args.hap_tool:
            needed.append('test_real_hap_tool_rejects_unsigned_package')
        if sys.platform == 'linux':
            needed.append('test_real_signed_deb_and_tampering')
        missing = sorted(set(needed) - set(passed))
        report.update(exit=proc.returncode, log=sha(log), missing=missing, **results)
        (base / 'report.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print('Passed', len(passed), 'Skipped', len(skipped), 'Missing', missing)
        require(proc.returncode == 0 and not missing and results['ran'] == len(passed) + len(skipped),
                f'Incomplete installer tests. See {log}')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--sdk', type=Path, required=True)
    parser.add_argument('--bootstrap', type=Path, required=True)
    parser.add_argument('--tests', type=Path, default=ROOT.parent / 'zan-lang/tests')
    parser.add_argument('--apk-shell', type=Path, help='External Android fixture and apksigner.jar')
    parser.add_argument('--hap-tool', type=Path, help='External DevEco hap-sign-tool.jar')
    parser.add_argument('--msi-release', type=Path, help='Opt into per-user setup, upgrade and removal under a random ID')
    parser.add_argument('--wix', type=Path, default=ROOT / 'build/tools/wix/wix.exe')
    run(parser.parse_args())

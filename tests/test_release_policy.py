"""Offline Windows release gate. Only run copied scripts against temporary fixtures."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import unittest
from unittest.mock import patch
import zipfile


ROOT = Path(__file__).resolve().parents[1]
THUMB = 'ab' * 20
SIGNING = json.dumps(dict(thumbprint=THUMB, timestamp='https://stamp.invalid/tsa'))
PACKAGES = ('Ai AppUpdate Data Desktop Diagnostics Drawing Formats Globalization Gui '
            'Gui.Markup Gui.Testing Gui.Workplace IO Json Linq Net Security Text Xml').split()
QA_INPUTS = ('snapshot_creation.py', 'recovery_rotation.py', 'RouteSvg.zan', 'route_svg.py',
             'storage_windows.ps1', 'storage_metadata.py', 'ai_branch_changes.py', 'test_storage_late.ps1',
             'SaveMetadataBarrier.zan', 'storage_metadata_late.py', 'storage_stage_integrity.py',
             'CreateStageBarrier.zan', 'WindowsLinkBarrier.zan', 'storage_windows_replace.py', 'storage_late_permissions.py',
             'storage_stage_identity.py', 'storage_stage_attachments.py', 'storage_stage_permissions.py',
             'storage_destination_identity.py',
             'storage_sharing.py', 'storage_interruption.py', 'verify_delivery.py')


def put(path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_bytes(data if isinstance(data, bytes) else data.encode())
    return path


def digest(data):
    return hashlib.sha256(data).hexdigest()


# No compiler, desktop tests, SDK utilities, certificates or network are used.
HARNESS = r"""
$ErrorActionPreference = 'Stop'
$env:ZAN_WIX = Join-Path $PWD 'wix.ps1'
function pwsh {
    $File = $args[2]
    $global:LASTEXITCODE = 0
    Add-Content steps.txt ($args -join ' ')
    if ($File -eq 'tests/test_preferences.ps1' -and $env:FAULT -eq 'preferences') {
        $global:LASTEXITCODE = 1
    }
    if ($File -eq 'qa/storage_windows.ps1' -and $env:FAULT -eq 'acl') {
        $global:LASTEXITCODE = 1
    }
    if ($File -eq 'qa/test_storage_late.ps1' -and $env:FAULT -eq 'late') {
        $global:LASTEXITCODE = 1
    }
    if ($File -eq 'scripts/build_app.ps1') {
        Copy-Item fixture.bin build/ZanMind.exe
        if ($env:FAULT -eq 'early') { [IO.File]::WriteAllText("$PWD/../sdk/packages/Zan.AppUpdate/src/main.zan", 'BBBB') }
    } elseif ($File -in 'scripts/package_installer.ps1','scripts/package_windows.ps1') {
        $options = @{}
        for ($i=3; $i -lt $args.Count; $i+=2) { $options[$args[$i].TrimStart('-')] = $args[$i+1] }
        & (Join-Path $PWD $File) @options
    }
}
function New-TestPackage($Path, $Content) {
    [IO.File]::WriteAllText($Path, $Content)
    $hash = (Get-FileHash -LiteralPath $Path).Hash.ToLowerInvariant()
    [IO.File]::WriteAllText("$Path.sha256", "$hash  $([IO.Path]::GetFileName($Path))`n")
}
function python {
    $global:LASTEXITCODE = 0
    if ($args[2] -notlike '*zan_installer.py') {
        Add-Content steps.txt ($args -join ' ')
        if (($args -contains 'qa/recovery_startup.py' -and $env:FAULT -eq 'cold') -or
            ($args -contains 'qa/storage_metadata.py' -and $env:FAULT -eq 'metadata') -or
            ($args -contains 'qa/storage_stage_integrity.py' -and $env:FAULT -eq 'stage') -or
            ($args -contains 'qa/storage_stage_identity.py' -and $env:FAULT -eq 'stage-id') -or
            ($args -contains 'qa/storage_destination_identity.py' -and $env:FAULT -eq 'destination-id') -or
            ($args -contains 'qa/storage_stage_attachments.py' -and $env:FAULT -eq 'stage-attachment') -or
            ($args -contains 'qa/storage_stage_permissions.py' -and $env:FAULT -eq 'stage-permission') -or
            ($args -contains 'qa/ai_branch_changes.py' -and $env:FAULT -eq 'branches')) {
            $global:LASTEXITCODE = 1
        }
        return
    }
    if ($args[0] -ne '-I' -or $args[1] -ne '-B' -or $args -notcontains '--out-dir') {
        throw 'Unexpected SDK installer arguments'
    }
    $out = $args[[array]::IndexOf($args, '--out-dir') + 1]
    $mode = 'unsigned'
    if ($args -contains '--signing') {
        $config = Get-Content -Raw -LiteralPath $args[[array]::IndexOf($args, '--signing') + 1] | ConvertFrom-Json
        $mode = if ($config.thumbprint -eq ('ab' * 20)) { 'signed' } else { 'empty' }
    }
    Set-Content sdk-called.txt $mode
    New-TestPackage (Join-Path $out 'test.msi') $mode
    if ($env:FAULT -eq 'zip') { New-TestPackage (Join-Path $out 'unexpected.zip') 'bad' }
    if ($env:FAULT -eq 'second') { New-TestPackage (Join-Path $out 'extra.msi') 'bad' }
    if ($env:FAULT -eq 'installer') { $global:LASTEXITCODE = 1 }
    if ($env:CHANGE) {
        $path = Join-Path $PWD $env:CHANGE
        [IO.File]::WriteAllText($path, 'BBBB')
    }
}
function Get-AuthenticodeSignature([string]$LiteralPath) {
    $type = [IO.Path]::GetExtension($LiteralPath)
    $status = if ($env:FAULT -eq "invalid$type") { 'NotSigned' } else { 'Valid' }
    $thumb = if ($env:FAULT -eq "wrong$type") { 'CC' * 20 } else { 'AB' * 20 }
    [pscustomobject]@{ Status=$status; SignatureType='Authenticode'; SignerCertificate=@{Thumbprint=$thumb} }
}
$params = @{}
if ($env:CONFIG) { $params.Signing = $env:CONFIG }
if ($env:FAULT -eq 'emptyPath') { $params.Signing = '' }
if ($env:UPDATE) { $params.UpdatePublicKey = 'scripts/local.pem' }
if ($env:DIRECT) { & ./scripts/package_installer.ps1 @params }
else { & ./scripts/release_windows.ps1 @params }
"""


class ReleasePolicy(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix='zan policy ')
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name) / 'project'
        self.sdk = self.root.parent / 'sdk'
        self.env = {k: v for k, v in os.environ.items()
                    if not k.upper().startswith(('GIT_', 'ZAN', 'PYTHONOPTIMIZE'))}
        self.env.update(GIT_CONFIG_NOSYSTEM='1', GIT_CONFIG_GLOBAL=os.devnull)
        scripts = self.root / 'scripts'
        scripts.mkdir(parents=True)
        for name in ('package_installer', 'package_windows', 'release_windows', 'release_policy'):
            script = ROOT / 'scripts' / (name + '.ps1')
            if script.exists():
                shutil.copyfile(script, scripts / script.name)
        put(scripts / 'toolchain.ps1', r"""
$ZanWindows = $true
function Resolve-ZanCompiler { (Resolve-Path ../sdk/bin/zanc.cmd).Path }
""")
        put(scripts / 'portable/Update.zan', 'AAAA')
        put(scripts / 'portable/trust.ps1', r"""
function Read-UpdatePublisher($Path) { return $true }
function New-PortableUpdater($Compiler,$PublicKey,$Version,$Work) {
    if ($env:FAULT -eq 'version') { $Version = '1.2.2' }
    [IO.File]::WriteAllText((Join-Path $Work 'portable.version'), $Version)
    $content = if ($env:FAULT -eq 'emptyHelper') { '' } else { 'helper' }
    [IO.File]::WriteAllText((Join-Path $Work 'ZanMindUpdate.exe'), $content)
}
""")
        put(self.root / 'run.ps1', HARNESS)
        put(self.root / 'wix.ps1', r"""
if ($args[0] -ne 'msi' -or $args[1] -ne 'decompile' -or $args[3] -ne '-x') { throw 'Unexpected WiX arguments' }
$cab = $args[4]
New-Item -ItemType Directory -Path $cab | Out-Null
Copy-Item signed.bin "$cab/File0"
Copy-Item README.md "$cab/File1"
Copy-Item PRIVACY.md "$cab/File2"
if ($env:FAULT -eq 'doc') { Copy-Item README.md "$cab/File2" -Force }
if ($env:FAULT -eq 'replace') { New-TestPackage $args[2] 'other' }
if ($env:FAULT -eq 'receipt') { Set-Content -LiteralPath ($args[2] + '.sha256') 'other' }
if ($env:FAULT -eq 'latezip') { New-TestPackage (Join-Path (Split-Path $args[2]) 'late.zip') 'other' }
$global:LASTEXITCODE = 0
""")
        put(self.root / 'VERSION', '1.2.3')
        put(self.root / 'README.md', 'docs')
        put(self.root / 'PRIVACY.md', 'privacy')
        for name in QA_INPUTS:
            put(self.root / 'qa' / name, 'AAAA')
        put(self.sdk / 'VERSION', '0.2.3')
        put(self.sdk / 'bin/zanc.cmd', '@echo zanc2 0.2.3 (fixture)\r\n')
        for path in ('scripts/zan_installer.py', 'scripts/zan_windows_installer.py',
                     'stdlib/System/IO.zan', 'src/runtime/Core/CoreAbi.zan', 'src/runtime/timer/rt_timer_abi.zan',
                     'src/accel/HwCpu.zan', 'src/accel/HwAes.zan',
                     'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'):
            put(self.sdk / path, 'AAAA')
        for name in PACKAGES:
            pkg = self.sdk / ('packages/Zan.' + name)
            put(pkg / 'zan.pkg', 'AAAA')
            put(pkg / 'src/main.zan', 'AAAA')
        (self.root / 'build').mkdir()
        # Minimal PE32+ fields used to compare the pre/post-signing content.
        image = bytearray(513)
        image[:2] = b'MZ'
        struct.pack_into('<I', image, 60, 128)
        image[128:132] = b'PE\0\0'
        struct.pack_into('<H', image, 152, 0x20b)
        put(self.root / 'fixture.bin', bytes(image))
        struct.pack_into('<I', image, 152 + 64, 123)
        struct.pack_into('<II', image, 152 + 144, 520, 8)
        put(self.root / 'signed.bin', bytes(image) + bytes(7) + b'testcert')
        for args in (['init', '-q'], ['add', 'VERSION'],
                     ['-c', 'user.name=Test', '-c', 'user.email=test@example.invalid', 'commit', '-qm', 'fixture']):
            subprocess.run(['git', *args], cwd=self.root, env=self.env, check=True)

    def gate(self, config=None, *, fail=False, fault='', change='', update=False, direct=False):
        if config is not None:
            put(self.root / 'scripts/private selector.json', config)
        env = dict(self.env, CONFIG='' if config is None else 'scripts/private selector.json',
                   UPDATE='1' if update else '', DIRECT='1' if direct else '', FAULT=fault, CHANGE=change)
        if update:
            put(self.root / 'scripts/local.pem', 'public-key-fixture')
        proc = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-File', 'run.ps1'],
                              cwd=self.root, env=env, stdout=subprocess.PIPE, stderr=subprocess.STDOUT,
                              encoding='utf-8', errors='replace', timeout=30)
        self.assertEqual(proc.returncode != 0, fail, proc.stdout)
        dirs = list((self.root / 'build').glob('release-*'))
        if fail or direct:
            self.assertFalse(dirs)
            return proc.stdout
        self.assertEqual(len(dirs), 1, proc.stdout)
        raw = (dirs[0] / 'release.json').read_text(encoding='utf-8-sig')
        for private in (THUMB, 'stamp.invalid', 'private selector', 'local.pem', 'public-key-fixture',
                        self.root.parent.name):
            self.assertNotIn(private, raw.lower())
        if config is not None:
            self.assertNotIn(digest(config.encode()), raw)
        report = json.loads(raw)
        for name, expected in report['packages'].items():
            self.assertEqual(digest((dirs[0] / name).read_bytes()), expected)
        return dirs[0], report

    def test_null_keeps_portable(self):
        path, report = self.gate('\ufeff null\n')
        self.assertEqual(len(list(path.glob('*.zip'))), 1)
        self.assertEqual((path / 'test.msi').read_text(), 'unsigned')

    def test_preferences_gate(self):
        self.assertIn('Release step failed', self.gate(fault='preferences', fail=True))
        self.assertEqual((self.root / 'steps.txt').read_text().splitlines(), [
            '-NoProfile -File scripts/test_core.ps1',
            '-NoProfile -File qa/storage_windows.ps1 build/mindmap_tests.exe',
            '-I -B qa/storage_metadata.py build/mindmap_tests.exe',
            '-NoProfile -File tests/test_preferences.ps1'])
        self.assertFalse((self.root / 'sdk-called.txt').exists())

    def test_qa_failures_prevent_packaging(self):
        for fault, step in [('acl', 'qa/storage_windows.ps1'), ('metadata', 'qa/storage_metadata.py'),
                            ('late', 'qa/test_storage_late.ps1'), ('stage', 'qa/storage_stage_integrity.py'),
                            ('stage-id', 'qa/storage_stage_identity.py'),
                            ('destination-id', 'qa/storage_destination_identity.py'),
                            ('stage-attachment', 'qa/storage_stage_attachments.py'),
                            ('stage-permission', 'qa/storage_stage_permissions.py'),
                            ('branches', 'qa/ai_branch_changes.py')]:
            with self.subTest(fault=fault):
                self.assertIn('Release step failed', self.gate(fault=fault, fail=True))
                self.assertIn(step, (self.root / 'steps.txt').read_text().splitlines()[-1])
                self.assertFalse((self.root / 'sdk-called.txt').exists())

    def test_cold_start_failure_prevents_packaging(self):
        self.assertIn('Release step failed', self.gate(fault='cold', fail=True))
        steps = (self.root / 'steps.txt').read_text()
        self.assertIn('qa/recovery_startup.py --exe', steps)
        self.assertIn('--backend both --rounds 12', steps)
        self.assertNotIn('scripts/package_', steps)
        self.assertFalse((self.root / 'sdk-called.txt').exists())

    def test_default_fingerprints(self):
        put(self.sdk / 'sdk-bootstrap-candidate.json', '{}')
        put(self.sdk / 'bin/ld.lld.exe', 'local linker')
        path, report = self.gate()
        self.assertFalse(report['signed'])
        self.assertNotIn('portableUpdater', report)
        self.assertEqual(report['sdkVersion'], '0.2.3')
        inputs = report['inputs']
        for name in QA_INPUTS:
            self.assertEqual(inputs['qa/' + name], digest(b'AAAA'))
        self.assertEqual(inputs['sdk/sdk-bootstrap-candidate.json'], digest(b'{}'))
        self.assertEqual(inputs['sdk/toolchain/ld.lld.exe'], digest(b'local linker'))
        self.assertEqual(inputs['sdk/VERSION'], digest(b'0.2.3'))
        self.assertEqual(inputs['sdk/packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'], digest(b'AAAA'))
        self.assertEqual(inputs['scripts/portable/Update.zan'], digest(b'AAAA'))
        self.assertEqual(inputs['scripts/portable/trust.ps1'],
                         digest((self.root / 'scripts/portable/trust.ps1').read_bytes()))
        expected = digest(f'{digest(b"AAAA")}  src/main.zan\n{digest(b"AAAA")}  zan.pkg\n'.encode())
        self.assertEqual(inputs['sdk/packages/Zan.AppUpdate'], expected)
        for name in PACKAGES:
            self.assertRegex(inputs['sdk/packages/Zan.' + name], '^[a-f0-9]{64}$')
        for key in ('stdlib', 'runtime', 'accel', 'compiler', 'zan_installer.py', 'zan_windows_installer.py'):
            self.assertRegex(inputs['sdk/' + key], '^[a-f0-9]{64}$')
        self.assertEqual(len(list(path.glob('*.zip'))), 1)

    def test_external_runtime_rejected(self):
        for key in ('ZAN_RUNTIME_OBJ', 'ZAN_RUNTIME_EXTRA_OBJS', 'ZAN_RUNTIME_BUNDLE_ROOT'):
            with self.subTest(variable=key), patch.dict(self.env, {key: 'external.obj'}):
                self.assertIn('external object overrides', self.gate(fail=True))

    def test_mismatched_seed_rejected_before_build(self):
        put(self.sdk / 'bin/zanc.cmd', '@echo zanc2 0.1.0 (stale seed)\r\n')
        self.assertIn('Compiler version does not match', self.gate(fail=True))
        self.assertFalse((self.root / 'steps.txt').exists())

    def test_empty_object_allows_update(self):
        path, report = self.gate(' { } ', update=True)
        with zipfile.ZipFile(next(path.glob('*.zip'))) as archive:
            self.assertEqual(report['portableUpdater'], digest(archive.read('ZanMindUpdate.exe')))
        self.assertEqual(report['inputs']['portable/publicKey'], digest(b'public-key-fixture'))
        self.assertEqual((path / 'test.msi').read_text(), 'unsigned')

    def test_signed_only(self):
        path, report = self.gate(SIGNING)
        self.assertTrue(report['signed'])
        self.assertEqual(list(report['packages']), ['test.msi'])
        self.assertFalse(list(path.glob('*.zip')))
        self.assertEqual((path / 'test.msi').read_text(), 'signed')

    def test_portable_helper_validation(self):
        self.assertIn('portable.version', self.gate(update=True, fault='version', fail=True))
        self.assertIn('ZanMindUpdate.exe', self.gate(update=True, fault='emptyHelper', fail=True))

    def test_invalid_requests_fail_before_packaging(self):
        for bad in ('', ' ', 'false', '0', '[]', '[{}]', '""', '{', '{"thumbprint":null}',
                    '{"thumbprint":"bad"}', '{"timestamp":"https://stamp.invalid"}',
                    '{"thumbprint":123}', '{"thumbprint":"' + THUMB + '","thumbprint":"' + THUMB + '"}',
                    json.dumps(dict(thumbprint=THUMB, timestamp='file:///bad')),
                    json.dumps(dict(thumbprint=THUMB, password='PRIVATE_SENTINEL')),
                    json.dumps(dict(Thumbprint=THUMB))):
            with self.subTest(bad=bad):
                output = self.gate(bad, fail=True)
                self.assertIn('Invalid Windows signing', output)
                self.assertNotIn('PRIVATE_SENTINEL', output)
        self.gate(fault='emptyPath', fail=True)
        self.gate(SIGNING, update=True, fail=True)
        self.assertFalse((self.root / 'sdk-called.txt').exists())
        self.assertFalse((self.root / 'build/ZanMind.exe').exists())

    def test_standalone_installer(self):
        for bad in ('false', '[]', '{"thumbprint":""}'):
            self.gate(bad, fail=True, direct=True)
        self.gate(fail=True, direct=True, fault='emptyPath')
        marker = self.root / 'sdk-called.txt'
        self.assertFalse(marker.exists())
        for config in ('null', '{}', SIGNING):
            self.gate(config, direct=True)
            self.assertEqual(marker.read_text().strip(), 'signed' if config == SIGNING else 'unsigned')

    def test_signed_rejections(self):
        for fault, reason in [('installer', 'Installer verification failed'), ('zip', 'Unexpected release'),
                              ('second', 'Unexpected release'), ('doc', 'Unexpected signed MSI payload'),
                              ('replace', 'Package changed'), ('latezip', 'Unexpected release'),
                              ('receipt', 'Invalid package checksum')] + [
                                  (f'{error}.{ext}', 'unexpected release signer')
                                  for error in ('wrong', 'invalid') for ext in ('exe', 'msi')]:
            with self.subTest(fault=fault):
                self.assertIn(reason, self.gate(SIGNING, fault=fault, fail=True))
        signed = self.root / 'signed.bin'
        changed = bytearray(signed.read_bytes())
        changed[500] ^= 1
        signed.write_bytes(changed)
        self.assertIn('differs from tested', self.gate(SIGNING, fail=True))

    def test_changes_during_acceptance(self):
        for path in ('../sdk/packages/Zan.AppUpdate/src/main.zan', '../sdk/packages/Zan.AppUpdate/zan.pkg',
                     '../sdk/packages/Zan.Security/src/new.zan', '../sdk/stdlib/System/IO.zan',
                     '../sdk/packages/Zan.Gui/src/Zan/Gui/icons/tabler.json', 'scripts/portable/Update.zan',
                     'scripts/portable/trust.ps1', '../sdk/VERSION', 'qa/storage_metadata.py',
                     'qa/ai_branch_changes.py', 'qa/storage_stage_integrity.py', 'qa/storage_stage_identity.py',
                     'qa/storage_destination_identity.py',
                     'qa/storage_stage_attachments.py', 'qa/storage_stage_permissions.py', 'qa/storage_sharing.py'):
            with self.subTest(path=path):
                source = self.root / path
                old = source.read_bytes() if source.exists() else None
                output = self.gate(change=path, fail=True)
                self.assertIn('Release inputs changed', output)
                if old is not None:
                    source.write_bytes(old)

    def test_changed_sdk_stops_before_signing(self):
        self.assertIn('Release inputs changed', self.gate(SIGNING, fault='early', fail=True))
        self.assertFalse((self.root / 'sdk-called.txt').exists())


if __name__ == '__main__':
    unittest.main(verbosity=2)

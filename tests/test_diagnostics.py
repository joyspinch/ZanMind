"""Offline, headless checks for the PowerShell 7 diagnostics exporter."""
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import tempfile
import unittest


SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "export_diagnostics.ps1"
USER = "PrivateUser_731"
TOKEN = "sk-fake-diagnostics-819"
DOCUMENT = "客户机密导图_738"
SECRET = f"C:\\Users\\{USER}\\{DOCUMENT}.xmind Bearer {TOKEN}"


class DiagnosticsTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory(prefix=f"诊断 [{USER}] ")
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name).resolve()
        self.script = self.root / "scripts" / SCRIPT.name
        self.script.parent.mkdir()
        shutil.copyfile(SCRIPT, self.script)
        self.version = self.root / "VERSION"
        self.version.write_bytes(b"1.2.3\r\n")
        self.app = self.root / "build"
        self.app.mkdir()
        self.exe = self.app / ("ZanMind.exe" if os.name == "nt" else "ZanMind")
        payload = b"\0\xff" + SECRET.encode()
        self.exe.write_bytes(payload)
        self.build = {"bytes": len(payload), "sha256": hashlib.sha256(payload).hexdigest()}
        self.release = self.root / "发布 [候选]"
        self.release.mkdir()
        self.manifest = self.release / "release.json"
        self.metadata = {
            "version": "1.2.3", "testedExe": self.build["sha256"],
            "revision": "ab" * 20, "sdkVersion": "0.2.22",
            "inputs": {SECRET: TOKEN}, "packages": {DOCUMENT: TOKEN},
            "username": USER, "errors": [SECRET], "errorCount": 999,
        }
        self.output = self.root / "导出 报告[1].json"
        profile = self.root / "ZanMind"
        profile.mkdir()
        for name in ("settings.json", "errors.log", DOCUMENT + ".xmind"):
            (profile / name).write_text(SECRET, encoding="utf-8")
        self.env = dict(os.environ, LOCALAPPDATA=str(self.root), USERNAME=USER,
                        OPENAI_API_KEY=TOKEN, POWERSHELL_TELEMETRY_OPTOUT="1",
                        POWERSHELL_UPDATECHECK="Off")

    def invoke(self, *args, success=False):
        result = subprocess.run(
            ["pwsh", "-NoProfile", "-NonInteractive", "-File", self.script, *args],
            cwd=self.release, env=self.env, capture_output=True, timeout=30,
        )
        console = result.stdout + result.stderr
        for value in (USER, TOKEN, DOCUMENT, str(self.root)):
            self.assertNotIn(value.encode(), console)
        if success:
            self.assertEqual(result.returncode, 0, console)
            self.assertEqual(result.stderr, b"")
            self.assertEqual(result.stdout.strip(), b"ZanMind diagnostics exported.")
            raw = self.output.read_bytes()
            for value in (USER, TOKEN, DOCUMENT, str(self.root)):
                self.assertNotIn(value.encode(), raw)
            return json.loads(raw.decode("utf-8"))
        self.assertNotEqual(result.returncode, 0, console)
        self.assertEqual(result.stdout, b"")
        self.assertTrue(result.stderr)
        self.assertFalse(self.output.exists())

    def check_schema(self, report, build, **optional):
        system = report["system"]
        self.assertEqual(set(system), {"os", "version", "architecture"})
        self.assertEqual(system["os"], {"Darwin": "macOS"}.get(platform.system(), platform.system()))
        self.assertRegex(system["version"], r"^[0-9]+(?:\.[0-9]+){1,3}\Z")
        self.assertIn(system["architecture"], {"X64", "X86", "Arm64", "Arm", "Armv6",
                                               "S390x", "LoongArch64", "Ppc64le", "RiscV64"})
        self.assertEqual(report, {
            "schemaVersion": 1, "system": system,
            "application": {"name": "ZanMind", "version": "1.2.3"},
            "build": build, **optional,
        })

    def test_default_is_minimal_and_ignores_nearby_files(self):
        self.manifest.write_text(SECRET, encoding="utf-8")
        report = self.invoke("-OutFile", Path("..") / self.output.name, success=True)
        self.check_schema(report, self.build)

    def test_release_allowlist_and_explicit_zero(self):
        self.manifest.write_text(json.dumps(self.metadata, ensure_ascii=False), encoding="utf-8")
        installed = self.root / "安装 目录"
        self.app.rename(installed)
        report = self.invoke("-OutFile", self.output, "-AppDir", installed,
                             "-ReleaseDir", self.release, "-ErrorCount", "0", success=True)
        self.check_schema(report, dict(self.build, revision="ab" * 20, sdkVersion="0.2.22"),
                          errorCount=0)
        self.assertIs(type(report["errorCount"]), int)

    def test_manual_count_and_no_overwrite(self):
        report = self.invoke("-OutFile", self.output, "-ErrorCount", "2147483647", success=True)
        self.check_schema(report, self.build, errorCount=2147483647)
        existing = self.root / "已有文件.json"
        self.output.rename(existing)
        before = existing.read_bytes()
        self.invoke("-OutFile", existing)
        self.assertEqual(existing.read_bytes(), before)

    def test_bad_arguments(self):
        for args in [
            ("-ErrorCount", "-1"), ("-ErrorCount", "1.5"), ("-ErrorCount", "2147483648"),
            ("-ErrorCount", "1\n" + TOKEN), ("-ErrorCount",), ("-Log", SECRET),
            ("-ErrorCount", "1", "-errorcount", "2"), ("-AppDir", self.root / USER),
        ]:
            with self.subTest(args=args):
                self.invoke("-OutFile", self.output, *args)
        self.invoke()
        self.invoke("-OutFile", self.root / USER / "missing.json")
        self.invoke("-OutFile", self.root / "report.txt")
        self.assertFalse((self.root / "report.txt").exists())

    def test_invalid_version_and_empty_binary(self):
        self.version.write_text("1.2.3\n" + SECRET, encoding="utf-8")
        self.invoke("-OutFile", self.output)
        self.version.write_bytes(b"1.2.3")
        self.exe.write_bytes(b"")
        self.invoke("-OutFile", self.output)

    def test_redirected_directory_is_rejected_for_input_and_output(self):
        link = self.root / "重定向"
        if os.name == "nt":
            # Junctions do not need the Windows developer mode symlink privilege.
            subprocess.run(
                ["pwsh", "-NoProfile", "-NonInteractive", "-Command",
                 "$target = [IO.Path]::Combine($PWD.ProviderPath, 'build'); "
                 "New-Item -ItemType Junction -Path '重定向' -Target $target -ErrorAction Stop | Out-Null"],
                cwd=self.root, env=self.env, check=True, timeout=30,
            )
        else:
            link.symlink_to(self.app, target_is_directory=True)
        self.assertTrue((link / self.exe.name).is_file())
        self.invoke("-OutFile", self.output, "-AppDir", link)
        self.invoke("-OutFile", link / self.output.name)
        self.assertFalse((self.app / self.output.name).exists())

    def test_bad_or_mismatched_release_fails_closed(self):
        for change in (None, {"version": "1.2.4"}, {"testedExe": "0" * 64},
                       {"revision": TOKEN}, {"sdkVersion": "1.2.3\n" + SECRET}):
            with self.subTest(change=change):
                text = SECRET if change is None else json.dumps({**self.metadata, **change})
                self.manifest.write_text(text, encoding="utf-8")
                self.invoke("-OutFile", self.output, "-ReleaseDir", ".")


if __name__ == "__main__":
    unittest.main()

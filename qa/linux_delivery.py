"""Exercise SDK-built DEBs without running ZanMind. See docs/LINUX_DELIVERY.md."""
import argparse
import configparser
import hashlib
import json
import os
from pathlib import Path
import platform
import shlex
import shutil
import stat
import struct
import subprocess
import sys
import tempfile
import zipfile


PROJECT = Path(__file__).resolve().parents[1]
PACKAGE = "org.zan.zanmind"
PROGRAM = "usr/bin/ZanMind"
DOCS = ("README.md", "PRIVACY.md")
CJK_FONTS = "fonts-noto-cjk | fonts-wqy-microhei"
HOST_FILES = (Path("/var/lib/dpkg/status"), Path("/var/log/dpkg.log"))


def require(ok, message):
    if not ok:
        raise RuntimeError(message)


def sha(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def inventory(base):
    files = {}
    for path in sorted(base.rglob("*")):
        info = path.lstat()
        if stat.S_ISDIR(info.st_mode):
            continue
        require(stat.S_ISREG(info.st_mode), f"Unexpected file type at {path}")
        files[str(path.relative_to(base))] = {
            "sha256": sha(path), "mode": oct(stat.S_IMODE(info.st_mode)),
            "uid": info.st_uid, "gid": info.st_gid, "bytes": info.st_size,
        }
    return files


def seed(home):
    settings = home / ".config/ZanMind/settings.json"
    settings.parent.mkdir(parents=True)
    settings.write_text('{"language":"zh-CN","skinIndex":2}\n')
    for relative in ("Documents/验收.xmind", ".local/state/ZanMind/recovery/1730000000000-qa.xmind"):
        path = home / relative
        path.parent.mkdir(parents=True)
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("content.json", json.dumps([{"id": "s", "rootTopic": {
                "id": "r", "title": relative}}]))
    for path in home.rglob("*"):
        if path.is_file():
            path.chmod(0o600)


def desktop_check(root, files):
    entries = [name for name in files if Path(name).parent == Path("usr/share/applications")
               and name.endswith(".desktop")]
    if len(entries) != 1:
        return f"Expected one system .desktop launcher, found {entries}"
    parser = configparser.ConfigParser(interpolation=None)
    parser.optionxform = str
    try:
        parser.read_string((root / entries[0]).read_text())
        entry = parser["Desktop Entry"]
        command = shlex.split(entry["Exec"])
        if (entry["Type"] == "Application" and entry["Name"] == "ZanMind"
                and command == ["/" + PROGRAM] and entry["Icon"] == PACKAGE
                and not entry.getboolean("Terminal", fallback=True)
                and not entry.getboolean("Hidden", fallback=False)
                and not entry.getboolean("NoDisplay", fallback=False)):
            return None
    except (configparser.Error, ValueError, KeyError) as exc:
        return f"Invalid desktop entry: {exc}"
    return "Check desktop Type, Name, Exec and visibility"


def exercise(args, work, out, report):
    root = work / "root"
    admin = root / "var/lib/dpkg"
    home = root / "home/qa"
    admin.mkdir(parents=True)
    (admin / "status").touch()
    seed(home)
    env = {"PATH": "/usr/sbin:/usr/bin:/sbin:/bin", "LC_ALL": "C.UTF-8", "HOME": str(work),
           "TMPDIR": str(work)}
    scope = [f"--root={root}", f"--admindir={admin}"]
    dpkg = ["dpkg", *scope, f"--log={work}/dpkg.log", "--no-triggers"]

    def run(*args):
        cmd = list(map(str, args))
        with (out / "commands.log").open("a") as log:
            print("$", shlex.join(cmd), file=log, flush=True)
            proc = subprocess.run(cmd, cwd=work, env=env, capture_output=True,
                                  stdin=subprocess.DEVNULL, text=True, timeout=600)
            print(proc.stdout, proc.stderr, f"exit={proc.returncode}", sep="\n", file=log)
        proc.check_returncode()
        return proc.stdout.strip()

    arch = run("dpkg", "--print-architecture")
    target, machine = {"amd64": ("x64", 62), "arm64": ("arm64", 183)}[arch]
    report.update(arch=arch, dpkg=run("dpkg", "--version").splitlines()[0], root=str(root))
    installer = args.sdk_root.resolve() / "scripts/zan_installer.py"
    supports_fonts = "--deb-recommends" in run(sys.executable, "-I", "-B", installer, "--help")
    report["font_recommendation"] = CJK_FONTS if supports_fonts else None
    report["scripts"] = {str(p): sha(p) for p in (
        Path(__file__), installer, installer.with_name("zan_unix_installer.py"))}
    version = (PROJECT / "VERSION").read_text().strip()
    run("dpkg", "--compare-versions", args.previous_version, "lt", version)
    expected = {}
    icon = PROJECT / "assets/ZanMind.ico"
    ico = icon.read_bytes()
    frames = [struct.unpack_from("<BB6xII", ico, 6+16*i) for i in range(int.from_bytes(ico[4:6], "little"))]
    (size, pos), = [(size, pos) for w, h, size, pos in frames if w == h == 0]
    png = ico[pos:pos+size]
    require(png.startswith(b"\x89PNG\r\n\x1a\n") and len(png) == size, "Expected 256x256 PNG")
    expected[f"usr/share/icons/hicolor/256x256/apps/{PACKAGE}.png"] = hashlib.sha256(png).hexdigest()
    extras = []
    for name in DOCS:
        copy = work / name
        shutil.copyfile(PROJECT / name, copy)
        expected[f"usr/share/doc/{PACKAGE}/{name}"] = sha(copy)
        extras.extend(["--extra", copy])

    def package(label, number, source):
        stage = work / label
        stage.mkdir()
        binary = stage / "ZanMind"
        if args.synthetic:
            binary.write_text(f"#!/bin/sh\n# synthetic {number}\nexit 0\n")
        else:
            require(source.is_file() and os.access(source, os.X_OK), f"Expected executable {source}")
            shutil.copyfile(source, binary)
            with binary.open("rb") as file:
                header = file.read(64)
            require(header.startswith(b"\x7fELF\x02\x01") and
                    int.from_bytes(header[18:20], "little") == machine,
                    f"Expected native ELF64 {source}")
            require(sha(source) == sha(binary), f"Changed input {source}")
            run("readelf", "-h", "-lW", binary)
        binary.chmod(0o755)
        digest = sha(binary)
        # Keep the previous package free of recommendations to exercise the upgrade.
        fonts = ["--deb-recommends", CJK_FONTS] if supports_fonts and label == "upgrade" else []
        run(sys.executable, "-I", "-B", installer, "--target", "linux", "--arch", target,
            "--name", "ZanMind", "--id", PACKAGE, "--version", number,
            "--source", binary, "--out-dir", stage, "--desktop-icon", icon, *fonts, *extras)
        deb, = stage.glob("*.deb")
        receipt = deb.with_suffix(".deb.sha256")
        checksum = sha(deb)
        require(receipt.read_text() == f"{checksum}  {deb.name}\n" and
                deb.name.endswith(f"-{checksum[:12]}.deb"), "SDK checksum mismatch")
        for path in (deb, receipt):
            shutil.copyfile(path, out / path.name)
            require(sha(path) == sha(out / path.name), "Evidence copy mismatch")
        run("dpkg-deb", "--info", deb)
        require(run("dpkg-deb", "--field", deb, "Recommends") == (CJK_FONTS if fonts else ""),
                "Incorrect Debian font recommendation")
        run("dpkg-deb", "--contents", deb)
        control = stage / "control"
        run("dpkg-deb", "--control", deb, control)
        require(set(inventory(control)) == {"control"}, "Unexpected control files or hooks")
        report["packages"][label] = {
            "source": "synthetic" if args.synthetic else str(source.resolve()),
            "version": number, "binary_sha256": digest, "deb": deb.name, "sha256": checksum,
            "control": (control / "control").read_text(),
        }
        return deb

    previous = package("install", args.previous_version, args.previous_source)
    current = package("upgrade", version, args.source)
    packages = report["packages"]
    require(packages["install"]["binary_sha256"] != packages["upgrade"]["binary_sha256"],
            "Use different binaries to prove replacement")
    users = inventory(home)
    report["before"] = users
    for label, deb in (("install", previous), ("upgrade", current), ("remove", None)):
        if deb:
            meta = packages[label]
            require(sha(deb) == meta["sha256"], "Package changed before install")
            run(*dpkg, "--install", deb)
        else:
            run(*dpkg, "--remove", PACKAGE)
        state = run("dpkg-query", *scope, "-W", "-f=${Package} ${Version} ${Architecture} ${Status}\\n")
        shutil.copyfile(admin / "status", out / f"{label}.status")
        files = {"usr/" + k: v for k, v in inventory(root / "usr").items()}
        step = {"status": state, "files": files, "user_data": inventory(home)}
        report["steps"][label] = step
        require(step["user_data"] == users, f"{label}: user data changed")
        if deb:
            require(state == f"{PACKAGE} {meta['version']} {arch} install ok installed",
                    f"{label}: unexpected package state {state}")
            expected[PROGRAM] = meta["binary_sha256"]
            for name, digest in expected.items():
                info = files[name]
                require(info["sha256"] == digest and info["uid"] == info["gid"] == 0
                        and info["mode"] == ("0o755" if name == PROGRAM else "0o644"),
                        f"{label}: invalid {name}")
            owned = run("dpkg-query", *scope, "-L", PACKAGE).splitlines()
            require(all("/" + name in owned for name in files), "Unowned installed files")
            problem = desktop_check(root, files)
            step["desktop"] = problem or "PASS"
            if problem:
                report["failures"].append(f"{label}: {problem}")
        else:
            require(not state and not files, "Package state or files left after removal")
        step["lifecycle"] = "PASS"


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-root", type=Path, default=PROJECT.parent / "zan-lang")
    parser.add_argument("--source", type=Path)
    parser.add_argument("--previous-source", type=Path)
    parser.add_argument("--previous-version", default="0.0.1")
    parser.add_argument("--synthetic", action="store_true")
    args = parser.parse_args()
    if args.synthetic and (args.source or args.previous_source):
        parser.error("Choose either synthetic or ELF payloads")
    if not args.synthetic and not (args.source and args.previous_source):
        parser.error("Provide --source and --previous-source, or explicitly use --synthetic")
    if sys.platform != "linux" or os.geteuid() != 0:
        parser.error("Use unshare -Ur as a non-root Linux user")
    mapping = Path("/proc/self/uid_map").read_text().split()
    if (len(mapping) != 3 or mapping[0] != "0" or mapping[1] == "0" or mapping[2] != "1"
            or any(os.access(path, os.W_OK) for path in HOST_FILES)):
        parser.error("Refusing host root or writable system dpkg state")
    base = PROJECT / "build/linux-delivery"
    base.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="run-", dir=base))
    report = {"payload": "synthetic" if args.synthetic else "ELF", "uid_map": mapping,
              "os": platform.freedesktop_os_release()["PRETTY_NAME"], "kernel": platform.release(),
              "packages": {}, "steps": {}, "failures": []}
    report["host_before"] = {str(p): sha(p) for p in HOST_FILES}
    try:
        with tempfile.TemporaryDirectory(prefix="zanmind-deb-", dir="/tmp") as tmp:
            work = Path(tmp)
            try:
                exercise(args, work, out, report)
            finally:
                if (work / "dpkg.log").exists():
                    shutil.copyfile(work / "dpkg.log", out / "dpkg.log")
    except Exception as exc:
        report["failures"].append(f"{type(exc).__name__}: {exc}")
    report["host_after"] = {str(p): sha(p) for p in HOST_FILES}
    if report["host_after"] != report["host_before"]:
        report["failures"].append("System dpkg state or log changed during run")
    report["result"] = "FAIL" if report["failures"] else "PASS"
    (out / "report.json").write_text(json.dumps(report, indent=2, ensure_ascii=False) + "\n")
    print(report["payload"], report["result"], out / "report.json")
    for message in report["failures"]:
        print(message)
    return int(bool(report["failures"]))


if __name__ == "__main__":
    sys.exit(main())

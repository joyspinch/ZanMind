"""Run the existing ZanMind Linux ELF only on a private offline Xvfb server."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import platform
import re
import resource
import struct
import subprocess
import sys
import tempfile
import time
import zipfile
import zlib


HERE = Path(__file__).resolve()
BASE = HERE.parents[1] / "build/linux-delivery"
DEFAULT_EXE = BASE / "cross-01/current/ZanMind"
EXPECTED = {"reset": "100%", "in": "120%", "out": "100%"}

# All mounts die with the private mount namespace. Never reuse WSLg's /tmp sockets.
ISOLATE = """
mount -t tmpfs -o mode=1777,nosuid,nodev tmpfs /tmp
if test -d /mnt/wslg; then
    mount -t tmpfs -o mode=0700,nosuid,nodev,noexec tmpfs /mnt/wslg
fi
mkdir -m 700 /tmp/home /tmp/runtime
export HOME=/tmp/home XDG_RUNTIME_DIR=/tmp/runtime
exec xvfb-run -a -e xvfb.log -s '-screen 0 1600x1000x24 -nolisten tcp -fbdir /tmp/home' "$@"
"""


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def capture(*cmd):
    return subprocess.check_output(cmd, text=True, timeout=5, stderr=subprocess.STDOUT)


def screenshot(path):
    # Xvfb's private XWD framebuffer, little-endian TrueColor BGRX.
    data = Path("/tmp/home/Xvfb_screen0").read_bytes()
    header = struct.unpack_from(">25I", data)
    if (header[1:6] != (7, 2, 24, 1600, 1000) or header[7] != 0 or header[11:13] != (32, 6400)
            or header[14:17] != (0xff0000, 0xff00, 0xff)):
        raise RuntimeError(f"Unexpected Xvfb pixel layout {header}")
    start = header[0] + 12 * header[19]
    pixels = data[start:start + 6400000]
    if len(pixels) != 6400000:
        raise RuntimeError("Short Xvfb frame")
    rgb = bytearray(4800000)
    rgb[0::3], rgb[1::3], rgb[2::3] = pixels[2::4], pixels[1::4], pixels[0::4]

    def chunk(tag, body):
        return struct.pack(">I", len(body)) + tag + body + struct.pack(">I", zlib.crc32(tag + body))

    rows = b"".join(b"\0" + rgb[i:i + 4800] for i in range(0, len(rgb), 4800))
    path.write_bytes(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">2I5B", 1600, 1000, 8, 2, 0, 0, 0))
                     + chunk(b"IDAT", zlib.compress(rows, 3)) + chunk(b"IEND", b""))
    return len(set(rgb))


def check_server():
    display = os.environ.get("DISPLAY", "")
    if not re.fullmatch(r":[1-9]\d+", display) or "WAYLAND_DISPLAY" in os.environ:
        raise RuntimeError("Expected a private Xvfb display")
    server = int(Path(f"/tmp/.X{display[1:]}-lock").read_text())
    proc = Path(f"/proc/{server}")
    network = os.readlink("/proc/self/ns/net")
    interfaces = Path("/proc/net/dev").read_text().splitlines()[2:]
    if (network == os.environ.pop("PARENT_NET") or network != os.readlink(proc / "ns/net")
            or os.readlink("/proc/self/ns/mnt") == os.environ.pop("PARENT_MNT")
            or (proc / "comm").read_text().strip() != "Xvfb"
            or b"-nolisten\x00tcp\x00" not in (proc / "cmdline").read_bytes()
            or Path("/proc/net/route").read_text().splitlines()[1:]
            or [line.split(":")[0].strip() for line in interfaces] != ["lo"]):
        raise RuntimeError("Refusing non-isolated display or network")
    Path("display.txt").write_text(capture("xdpyinfo"))
    return {"display": display, "xvfb_pid": server, "network_namespace": network,
            "mount_namespace": os.readlink("/proc/self/ns/mnt"),
            "interfaces": interfaces}


def fixture(path):
    topics = [{"id": f"n{i}", "title": f"Linux task {i}"} for i in range(3)]
    root = {"id": "root", "title": "原始文档", "children": {"attached": topics}}
    payload = [{"id": "sheet", "title": "Offline", "rootTopic": root}]
    with zipfile.ZipFile(path, "w") as archive:
        archive.writestr("content.json", json.dumps(payload, ensure_ascii=False))
    return payload


def instructions():
    yield "wait 2200"
    yield "redraw full"
    yield "dump tree initial.json"
    for stage, control in zip(EXPECTED, ("BtnZoomReset", "BtnZoomIn", "BtnZoomOut")):
        yield "clickid " + control
        yield "wait 400"
        yield "redraw full"
        yield f"dump tree {stage}.json"
    yield "quit"


def walk(node):
    yield node
    for child in node.get("kids", []):
        yield from walk(child)


def inspect_tree(path):
    tree = json.loads(path.read_bytes())
    nodes = list(walk(tree["root"]))
    canvas = next((n for n in nodes if n["name"] == "mindcanvas"), {})
    zoom = next((n for n in nodes if n["name"] == "BtnZoomReset"), {})
    return {
        "canvas": [canvas.get("w"), canvas.get("h")],
        "canvas_visible": bool(canvas.get("kind") == "MindCanvas" and canvas.get("visible")
                               and canvas["w"] > 0 and canvas["h"] > 0),
        "zoom": zoom.get("text") if zoom.get("visible") else None,
        "labels": [n["text"] for n in nodes if n.get("text") and not n["name"]],
    }


def session(exe, name):
    folder = Path.cwd() / name
    folder.mkdir()
    env = dict(os.environ, ZAN_UI_SCRIPT=str(folder / "steps.txt"), ZAN_UI_OUT=str(folder),
               ZAN_GUI_PLATFORM="x11", ZANMIND_LANG="en")
    for key in ("HOME", "XDG_CONFIG_HOME", "XDG_CACHE_HOME", "XDG_STATE_HOME",
                "XDG_DATA_HOME", "XDG_RUNTIME_DIR", "TMPDIR"):
        path = Path("/tmp") / name / key
        path.mkdir(mode=0o700, parents=True)
        env[key] = str(path)
    # A mapped window and a successful tree dump can both precede a failed swap.
    # Gate document loading on the same four completed frames as the demo.
    steps = list(instructions())
    steps.insert(steps.index("dump tree initial.json") + 1, "wait 1000")
    (folder / "steps.txt").write_text("\n".join(steps) + "\n")
    result = {"wait_for_present": True, "timeout": False, "frame_levels": {}, "frames": {}}
    cmd = [exe]
    if name == "document":
        doc = folder / "原始文档.xmind"
        payload = fixture(doc)
        cmd.append(doc)
        result["before_sha256"] = digest(doc)
        before = doc.stat()
    start = time.monotonic()
    windows = []
    with (folder / "stdout.log").open("wb") as stdout, (folder / "stderr.log").open("wb") as stderr:
        with subprocess.Popen(cmd, cwd=folder, env=env, stdin=subprocess.DEVNULL,
                              stdout=stdout, stderr=stderr) as app:
            try:
                # Keep timed diagnostics on a stalled presenter, but also capture
                # the actual first redraw even if it falls between two samples.
                samples = iter((1, 2, 4, 8, 16))
                due = next(samples)
                while app.poll() is None and time.monotonic() < start + 30:
                    presented = "initial" not in result["frames"] and (folder / "initial.json").is_file()
                    if presented:
                        sample = "initial"
                    elif due is not None and time.monotonic() >= start + due:
                        sample = str(due)
                        due = next(samples, None)
                    else:
                        if due is None and "initial" in result["frames"]:
                            break
                        time.sleep(.05)
                        continue
                    try:
                        text = capture("xwininfo", "-root", "-tree")
                    except subprocess.CalledProcessError:
                        if app.poll() is None:
                            raise
                        break
                    if text:
                        (folder / f"windows-{sample}.txt").write_text(text)
                        for xid in re.findall(r'^\s+(0x\w+)\s+"[^"]*ZanMind[^"]*"', text, re.M | re.I):
                            try:
                                info = capture("xwininfo", "-id", xid)
                            except subprocess.CalledProcessError:
                                if app.poll() is None:
                                    raise
                                break
                            (folder / f"window-{sample}-{xid}.txt").write_text(info)
                            if "Map State: IsViewable" in info:
                                windows.append(xid)
                                if sample != "1":
                                    frame = folder / f"frame-{sample}.png"
                                    result["frame_levels"][sample] = screenshot(frame)
                                    result["frames"][sample] = digest(frame)
                app.wait(timeout=max(0, start + 30 - time.monotonic()))
            except subprocess.TimeoutExpired:
                result["timeout"] = True
            finally:
                if app.poll() is None:
                    app.terminate()
                    try:
                        app.wait(timeout=2)
                    except subprocess.TimeoutExpired:
                        app.kill()
                        app.wait()
    result.update(exit=app.returncode, seconds=round(time.monotonic() - start, 2),
                  viewable_windows=sorted(set(windows)))
    # An all-white mapped window on a black Xvfb root has only two levels.
    result["nonblank"] = result["frame_levels"].get("initial", 0) > 16
    log = folder / "results.log"
    lines = log.read_text().splitlines() if log.exists() else []
    result["driver_done"] = lines[-2:] == ["quit", "DONE pass=0 fail=0 command_errors=0"]
    result["presents"] = [lines[i + 1] for i, line in enumerate(lines[:-1]) if line == "redraw full"]
    result["present_verified"] = result["presents"] == [
        f"dump tree -> {stage}.json" for stage in ("initial", *EXPECTED)]
    result["runtime_error"] = bool(re.search(r"guard \(|fatal \(|Unhandled exception",
        (folder / "stderr.log").read_text(errors="replace")))
    trees = {stage: inspect_tree(folder / f"{stage}.json") for stage in ("initial", *EXPECTED)
             if (folder / f"{stage}.json").exists()}
    result["trees"] = trees
    result["zoom"] = {stage: tree["zoom"] for stage, tree in trees.items() if stage in EXPECTED}
    result["zoom_verified"] = result["zoom"] == EXPECTED and all(t["canvas_visible"] for t in trees.values())
    if name == "document":
        settings = Path(env["XDG_CONFIG_HOME"]) / "ZanMind/settings.json"
        if settings.is_file():
            (folder / "settings.json").write_bytes(settings.read_bytes())
        recent = json.loads(settings.read_bytes()).get("recentFiles", []) if settings.is_file() else []
        result["in_recent"] = str(doc) in recent
        result["loaded"] = result["in_recent"] and any(
            re.search(r"\bTopics: 4\b", label) for label in trees.get("initial", {}).get("labels", []))
        result["after_sha256"] = digest(doc) if doc.is_file() else None
        result["unchanged"] = False
        if result["before_sha256"] == result["after_sha256"]:
            with zipfile.ZipFile(doc) as archive:
                result["unchanged"] = (archive.testzip() is None
                    and json.loads(archive.read("content.json")) == payload
                    and before.st_mtime_ns == doc.stat().st_mtime_ns)
    return result


def run(exe):
    report = {"os": platform.freedesktop_os_release()["PRETTY_NAME"], "kernel": platform.release(),
              "exe": str(exe), "sha256": digest(exe), "script_sha256": digest(HERE), "failures": []}
    try:
        report["isolation"] = check_server()
        report["backend"] = os.environ.get("ZAN_GUI_BACKEND", "default")
        Path("elf.txt").write_text(capture("file", exe) + capture("readelf", "-lW", "-d", exe))
        for name in ("presentation", "document"):
            test = session(exe, name)
            report[name] = test
            for field in ("viewable_windows", "nonblank", "driver_done", "present_verified",
                          "zoom_verified", "loaded", "unchanged"):
                if field in test and not test[field]:
                    report["failures"].append(f"{name}: {field}")
            if test["exit"] or test["timeout"] or test["runtime_error"]:
                report["failures"].append(f"{name}: abnormal exit or runtime error")
        if digest(exe) != report["sha256"]:
            report["failures"].append("ELF changed")
    except Exception as exc:
        report["failures"].append(f"{type(exc).__name__}: {exc}")
    report["result"] = "FAIL" if report["failures"] else "PASS"
    Path("report.json").write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n")
    print(report["result"], Path.cwd() / "report.json", report["failures"])
    return int(bool(report["failures"]))


if __name__ == "__main__":
    resource.setrlimit(resource.RLIMIT_CORE, (0, 0))
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--source", type=Path, default=DEFAULT_EXE, help="ZanMind Linux x86-64 ELF")
    parser.add_argument("--cpu", action="store_true", help="Select the SDK CPU renderer")
    parser.add_argument("--virtual", action="store_true", help=argparse.SUPPRESS)
    options = parser.parse_args()
    source = options.source.resolve()
    if not source.is_file() or not os.access(source, os.X_OK):
        parser.error(f"Expected executable {source}")
    with source.open("rb") as stream:
        header = stream.read(20)
    if not header.startswith(b"\x7fELF\x02\x01") or header[18:20] != b"\x3e\x00":
        parser.error("Expected x86-64 ELF")
    if options.virtual and Path.cwd().parent == BASE and Path.cwd().name.startswith("smoke-"):
        sys.exit(run(source))
    if options.virtual or os.geteuid() == 0:
        parser.error("Run as a normal Linux user")
    out = tempfile.mkdtemp(dir=BASE, prefix="smoke-")
    print(out, flush=True)
    sys.exit(subprocess.call(["unshare", "-Urnm", "--propagation", "private", "sh", "-ec",
                              ISOLATE, "linux-smoke", sys.executable, "-I", "-B", HERE, "--virtual",
                              "--source", source],
                             cwd=out, env={"PATH": "/usr/bin:/bin", "LC_ALL": "C.UTF-8",
                                           **({"ZAN_GUI_BACKEND": "cpu"} if options.cpu else {}),
                                           "ZAN_RUNTIME_CACHE_DIR": str(Path(out) / "runtime-cache"),
                                           "PARENT_NET": os.readlink("/proc/self/ns/net"),
                                           "PARENT_MNT": os.readlink("/proc/self/ns/mnt")}))

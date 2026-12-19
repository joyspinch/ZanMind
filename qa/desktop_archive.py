"""Windows ZanMind archive acceptance. Only --gui may start an application."""

import argparse
import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import re
import shutil
import struct
import subprocess
import sys
import tempfile
from zipfile import ZipFile, ZipInfo, ZIP_DEFLATED, ZIP_STORED


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "build/qa-desktop-archive"
BLOB = "resources/资料/附件 🌏.bin"
IMAGE = "resources/東京 café.png"
OPAQUE = "vendor/данные/e\u0301.dat"
TASKS = ("task-0", "task-50", "task-done")


def require(condition, message):
    if not condition:
        raise AssertionError(message)


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode("utf-8")


def decode(data):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            require(key not in obj, f"duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    return json.loads(data, object_pairs_hook=unique)


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def fixture():
    # No compiler dependency. Both historical controlPoints representations
    # and all three regressions occur in the same active sheet.
    task = {
        "id": "job", "title": "Desktop archive task", "href": "xap:" + BLOB,
        "markers": [{"markerId": "priority-1", "vendorMarker": {"label": "高", "flags": [1, None]}},
                    {"markerId": TASKS[0]}],
        "notes": {"plain": {"content": "原备注", "lang": "zh"}, "vendorNote": True},
    }
    root = {
        "id": "root", "title": "归档回归 🗺", "vendorTopic": [None, False, 3],
        "image": {"src": "xap:" + IMAGE, "width": 1, "height": 1, "vendorCrop": {"x": 0}},
        "children": {
            "attached": [task, {"id": "peer", "title": "另一分支"}],
            "callout": [
                {"id": "c1", "title": "第一标注", "vendorCallout": 1},
                {"id": "c2", "title": "第二标注", "vendorCallout": {"key": 2}, "href": "xmind:#job",
                 "children": {"attached": [{"id": "nested", "title": "标注子树"}]}},
                {"id": "c3", "title": "第三标注", "vendorCallout": 3},
            ],
            "vendorGroup": [{"id": "opaque", "title": "保留组"}],
        },
    }
    rels = [
        {"id": "r1", "end1Id": "job", "end2Id": "peer", "vendorRel": 1,
         "controlPoints": {"0": {"x": 3, "y": 4, "vendorCurve": "smooth"},
                           "1": {"x": 5, "y": 6, "vendorEnd": [2]}, "vendorUnit": "px"}},
        {"id": "r2", "end1Id": "root", "end2Id": "job",
         "controlPoints": [{"x": -8, "y": 2, "vendorCurve": "custom"},
                           {"x": 7, "y": 5}, {"vendorPoint": 3}]},
    ]
    sheets = [
        {"id": "a", "title": "非活动页", "theme": {"id": "light"},
         "rootTopic": {"id": "other", "title": "不应改动"}},
        {"id": "b", "title": "活动页", "theme": {"id": "custom", "vendorTheme": 7},
         "rootTopic": root, "relationships": rels, "vendorSheet": {"rev": 3}},
    ]
    resources = {
        "content.xml": ('<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0">'
                        '<sheet id="old"><topic id="xml"><title>旧稿</title></topic></sheet>'
                        '</xmap-content>').encode(),
        BLOB: bytes(range(256)) * 32768 + b"\xff\x00end",
        IMAGE: base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="),
        OPAQUE: b"\x00\xffvendor",
        "vendor/empty": b"",
    }
    entries = {key: {"vendorDescriptor": i} for i, key in enumerate(["content.json", "metadata.json", *resources])}
    entries[BLOB]["media-type"] = "application/octet-stream"
    docs = {
        "content.json": sheets,
        "metadata.json": {"activeSheetId": "b", "creator": {"name": "QA"}, "vendorMeta": [1, None]},
        "manifest.json": {"file-entries": entries, "vendorManifest": {"version": 9}},
    }
    return docs, resources


def expected_docs(docs, status):
    expected = copy.deepcopy(docs)
    task = expected["content.json"][1]["rootTopic"]["children"]["attached"][0]
    task["markers"][1]["markerId"] = status
    return expected


def write_archive(path, docs, resources):
    with ZipFile(path, "x") as z:
        for key, data in resources.items():
            z.writestr(ZipInfo(key), data, compress_type=ZIP_STORED if key == IMAGE else ZIP_DEFLATED)
        for key, obj in docs.items():
            z.writestr(ZipInfo(key), encode(obj), compress_type=ZIP_DEFLATED)


def compare(path, expected, actual):
    if isinstance(expected, dict) and isinstance(actual, dict):
        require(expected.keys() == actual.keys(), f"{path} differing keys {expected.keys() ^ actual.keys()}")
        for key, value in expected.items():
            compare(f"{path}.{key}", value, actual[key])
    elif isinstance(expected, list) and isinstance(actual, list):
        require(len(expected) == len(actual), f"{path} length {len(expected)} -> {len(actual)}")
        for i, value in enumerate(expected):
            compare(f"{path}[{i}]", value, actual[i])
    else:
        require(expected == actual and isinstance(expected, bool) == isinstance(actual, bool),
                f"{path} expected {expected!r}, got {actual!r}")


def verify_archive(path, docs, resources, status):
    expected = expected_docs(docs, status)
    hashes = {}
    with ZipFile(path) as z, path.open("rb") as raw:
        names = z.namelist()
        require(len(names) == len(set(names)), f"{path}: duplicate ZIP member")
        diff = set(names) ^ (docs.keys() | resources.keys())
        require(not diff, f"{path}: different ZIP members {diff}")
        for item in z.infolist():
            name = item.filename
            if not name.isascii():
                raw.seek(item.header_offset + 6)
                local_flags, = struct.unpack("<H", raw.read(2))
                require(local_flags & item.flag_bits & 0x800, f"{name} missing ZIP UTF-8 flag")
            data = z.read(item)  # validates local name, decompression and CRC
            hashes[name] = hashlib.sha256(data).hexdigest()
            if name in expected:
                compare(name, expected[name], decode(data))
            else:
                require(hashes[name] == hashlib.sha256(resources[name]).hexdigest(), f"{name} SHA-256 changed")
    return {"path": str(path), "sha256": digest(path), "task": status, "entries": hashes}


def steps(reopen, wait_ms):
    def click(name):
        return [f"clickid {name}", "wait 450", "redraw full"]

    commands = [f"wait {wait_ms}", "redraw full", *click("BtnBoard"), "dump tree opened.json"]
    if not reopen:
        commands += [*click("Board1Item0Right"), "dump tree editing.json"]
    commands += [*click("BoardClose"), *click("BtnSnapshots"), *click("SnapshotNote"),
                 "type " + ("after-reopen" if reopen else "before-save"), "wait 350", "redraw full",
                 *click("SnapshotTake"), "wait 750", "redraw full", "dump tree snapshot.json",
                 "keydown 27 0", "keyup 27 0", "wait 500", "redraw full"]
    if not reopen:
        commands += [*click("BtnBoard"), *click("Board2Item0Right"), "dump tree finished.json",
                     *click("BoardClose"), *click("Save"), f"wait {wait_ms}", "redraw full"]
    return [*commands, "dump tree end.json", "quit"]


def check_targets(tree, stage, required):
    active = {n["name"] for n in tree["inputTargets"] if n["visible"] and n["enabled"]}
    missing = set(required) - active
    require(not missing, f"{stage}: missing active controls {missing}")


def check_driver(folder, reopen):
    diagnostics = (folder / "diagnostics.log").read_text(encoding="utf-8", errors="replace")
    require(not re.search(r"guard \(|Unhandled exception", diagnostics), f"{folder}: runtime error")
    log = (folder / "results.log").read_text(encoding="utf-8")
    require(re.search(r"quit\s+DONE pass=\d+ fail=0 command_errors=0\s*\Z", log),
            f"{folder}: incomplete UiDriver run or command failure")
    targets = {
        "opened": ["BoardClose", "Board3Item0Left" if reopen else "Board1Item0Right"],
        "snapshot": ["SnapshotRestore0", "SnapshotDelete0"],
        "end": ["BtnBoard", "BtnSnapshots"],
    }
    if not reopen:
        targets.update(editing=["Board2Item0Right"], finished=["Board3Item0Left"])
    require(log.count("clickid @Save ") == int(not reopen), "wrong Save command count")
    for stage, required in targets.items():
        check_targets(decode((folder / f"{stage}.json").read_bytes()), stage, required)


def snapshot_path(folder, doc, label):
    history = folder / "ZanMind/snapshots"
    records = decode((history / "index.json").read_bytes())
    require(isinstance(records, list) and len(records) == 1, "expected one indexed snapshot")
    record = records[0]
    require(re.fullmatch(r"[a-zA-Z0-9_-]{1,128}", record["id"]), "invalid snapshot ID")
    path = history / (record["id"] + ".xmind")
    require(list(history.glob("*.xmind")) == [path] and not path.is_symlink(), "snapshot/index mismatch")
    require(record["label"] == label and record["documentName"] == doc.name, "wrong snapshot label or document")
    require(Path(record["filePath"]) == path, "snapshot path mismatch")
    key = "file-" + hashlib.sha256(str(doc.resolve()).lower().encode()).hexdigest()
    require(record["documentKey"].lower() == key, "snapshot document key mismatch")
    return path


def launch(folder, exe, doc, reopen, wait_ms):
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("ZANMIND_", "ZAN_UI_"))}
    for key in ("LOCALAPPDATA", "APPDATA", "USERPROFILE", "HOME", "XDG_CONFIG_HOME", "XDG_STATE_HOME",
                "TEMP", "TMP", "ZAN_UI_OUT"):
        env[key] = str(folder)
    script = folder / "steps.txt"
    env.update(ZAN_UI_SCRIPT=str(script), ZANMIND_LANG="en")
    profile = folder / "ZanMind"
    profile.mkdir()
    (profile / "settings.json").write_bytes(encode({"language": "en"}))
    commands = steps(reopen, wait_ms)
    script.write_text("\n".join(commands) + "\n", encoding="utf-8")
    with (folder / "diagnostics.log").open("wb") as log:
        subprocess.run([str(exe), str(doc)], cwd=folder, env=env, stdin=subprocess.DEVNULL,
                       stdout=log, stderr=subprocess.STDOUT, timeout=60 + 2 * wait_ms / 1000, check=True)
    check_driver(folder, reopen)


def desktop(run, exe, wait_ms, docs, resources, report):
    require(os.name == "nt" and exe.is_file(), "Windows and an existing ZanMind.exe are required")
    report.update(exe=str(exe), exe_sha256=digest(exe), wait_ms=wait_ms)
    doc = run / "工作副本.xmind"
    shutil.copyfile(run / "input.xmind", doc)
    require(digest(doc) == report["input"]["sha256"], "working copy differs from input")
    for reopen, name, label in [(False, "edit", "before-save"), (True, "reopen", "after-reopen")]:
        folder = run / name
        folder.mkdir()
        report["stage"] = name
        require(digest(exe) == report["exe_sha256"], "executable changed between sessions")
        if reopen:
            require(digest(doc) == report["saved"]["sha256"], "saved file changed before reopening")
        launch(folder, exe, doc, reopen, wait_ms)
        require(digest(exe) == report["exe_sha256"], "executable changed during session")
        report["stage"] = label
        snap = snapshot_path(folder, doc, label)
        report[label] = verify_archive(snap, docs, resources, TASKS[2 if reopen else 1])
        if not reopen:
            report["stage"] = "saved"
            report["saved"] = verify_archive(doc, docs, resources, TASKS[2])
        else:
            require(digest(doc) == report["saved"]["sha256"], "reopening changed the saved archive")
    require(digest(Path(report["before-save"]["path"])) == report["before-save"]["sha256"],
            "reopening changed the earlier snapshot")
    report["stage"] = "complete"


def self_test(run, docs, resources, report):
    # Simulated outputs exercise the same comparison code without a child process.
    for reopen, name, status in [(False, "edit", TASKS[1]), (True, "reopen", TASKS[2])]:
        commands = steps(reopen, 4500)
        (run / f"{name}-steps.txt").write_text("\n".join(commands) + "\n", encoding="utf-8")
        require(commands[-1] == "quit" and commands.count("clickid SnapshotTake") == 1, name)
        require(commands.count("clickid Save") == int(not reopen), f"{name}: wrong save count")
        path = run / f"simulated-{status}.xmind"
        write_archive(path, expected_docs(docs, status), resources)
        report[status] = verify_archive(path, docs, resources, status)

    failures = report["rejected"] = {}

    def reject(name, check, fragment):
        try:
            check()
        except AssertionError as exc:
            require(fragment in str(exc), f"{name}: unexpected failure {exc}")
            failures[name] = str(exc)
        else:
            raise AssertionError(f"{name}: mutation not detected")

    for name, fragment in [("marker", "vendorMarker"), ("curve", "vendorCurve"),
                           ("extra-point", "controlPoints length"), ("callout", "callout length"),
                           ("order", "callout[0].id"), ("manifest", "vendorDescriptor"),
                           ("attachment", "SHA-256"), ("resource", "different ZIP members"),
                           ("metadata", "activeSheetId"), ("xml", "content.xml SHA-256")]:
        changed = expected_docs(docs, TASKS[1])
        files = resources.copy()
        sheet = changed["content.json"][1]
        children = sheet["rootTopic"]["children"]
        if name == "marker":
            del children["attached"][0]["markers"][0]["vendorMarker"]
        elif name == "curve":
            del sheet["relationships"][0]["controlPoints"]["0"]["vendorCurve"]
        elif name == "extra-point":
            sheet["relationships"][1]["controlPoints"].pop()
        elif name == "callout":
            children["callout"].pop(1)
        elif name == "order":
            children["callout"].reverse()
        elif name == "manifest":
            del changed["manifest.json"]["file-entries"][BLOB]["vendorDescriptor"]
        elif name == "attachment":
            files[BLOB] = files[BLOB][:-1] + b"!"
        elif name == "resource":
            del files[OPAQUE]
        elif name == "metadata":
            changed["metadata.json"]["activeSheetId"] = "a"
        elif name == "xml":
            files["content.xml"] += b" "
        path = run / f"broken-{name}.xmind"
        write_archive(path, changed, files)
        reject(name, lambda: verify_archive(path, docs, resources, TASKS[1]), fragment)
    reject("stale", lambda: verify_archive(run / "input.xmind", docs, resources, TASKS[2]), "markerId")
    reject("duplicate-key", lambda: decode(b'{"a":1,"a":2}'), "duplicate JSON")
    reject("missing-ui", lambda: check_targets({"inputTargets": []}, "opened", ["BoardClose"]), "BoardClose")

    # Synthetic driver data lives only under self-*/simulated-driver.
    folder = run / "simulated-driver"
    history = folder / "ZanMind/snapshots"
    history.mkdir(parents=True)
    doc = run / "input.xmind"
    snap = history / "sample.xmind"
    shutil.copyfile(run / "simulated-task-50.xmind", snap)
    record = {"id": "sample", "filePath": str(snap), "label": "before-save", "documentName": doc.name,
              "documentKey": "file-" + hashlib.sha256(str(doc.resolve()).lower().encode()).hexdigest()}
    (history / "index.json").write_bytes(encode([record]))
    require(snapshot_path(folder, doc, "before-save") == snap, "wrong indexed file")
    reject("wrong-snapshot", lambda: snapshot_path(folder, doc, "after-reopen"), "wrong snapshot label")
    (folder / "diagnostics.log").write_text("", encoding="utf-8")
    for stage, names in {"opened": ["BoardClose", "Board1Item0Right"], "editing": ["Board2Item0Right"],
                         "finished": ["Board3Item0Left"], "snapshot": ["SnapshotRestore0", "SnapshotDelete0"],
                         "end": ["BtnBoard", "BtnSnapshots"]}.items():
        targets = [{"name": n, "visible": 1, "enabled": 1} for n in names]
        (folder / f"{stage}.json").write_bytes(encode({"inputTargets": targets}))
    log = folder / "results.log"
    log.write_text("clickid @Save (retained)\nquit\nDONE pass=0 fail=0 command_errors=0\n", encoding="utf-8")
    check_driver(folder, False)
    log.write_text("quit\nDONE pass=0 fail=0 command_errors=1\n", encoding="utf-8")
    reject("driver-error", lambda: check_driver(folder, False), "command failure")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group(required=True)
    modes.add_argument("--self-test", action="store_true", help="synthetic data only, no GUI")
    modes.add_argument("--gui", action="store_true", help="start two Windows desktop sessions")
    parser.add_argument("--exe", type=Path, default=ROOT / "build/ZanMind.exe")
    parser.add_argument("--wait-ms", type=int, default=4500, help="startup and save wait per operation")
    args = parser.parse_args()
    if not 1000 <= args.wait_ms <= 120000:
        parser.error("--wait-ms must be between 1000 and 120000")
    OUT.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(dir=OUT, prefix="gui-" if args.gui else "self-"))
    print(run, flush=True)
    report = {"mode": "gui" if args.gui else "self-test", "passed": False}
    try:
        docs, resources = fixture()
        source = run / "input.xmind"
        write_archive(source, docs, resources)
        report["input"] = verify_archive(source, docs, resources, TASKS[0])
        if args.gui:
            desktop(run, args.exe.resolve(), args.wait_ms, docs, resources, report)
        else:
            self_test(run, docs, resources, report)
        require(digest(source) == report["input"]["sha256"], "baseline changed")
        report["passed"] = True
    except Exception as exc:
        report["error"] = f"{type(exc).__name__}: {exc}"
        print("FAIL", report["error"], file=sys.stderr)
        return 1
    finally:
        (run / "report.json").write_bytes(encode(report))
    print("PASS desktop archive GUI" if args.gui else "PASS fixture and assertions only (no GUI)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

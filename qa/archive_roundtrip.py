"""Offline Windows archive compatibility checks. Run with python -B qa/archive_roundtrip.py."""

import base64
import copy
import hashlib
import json
import os
from pathlib import Path
import random
import struct
import subprocess
import sys
import tempfile
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo


ROOT = Path(__file__).resolve().parents[1]
ZANC = Path(os.environ.get("ZANC") or ROOT.parent / "zan-lang/build/zanc.exe")
if not ZANC.is_absolute():
    raise SystemExit("ZANC must be an absolute path to the Zan compiler.")
if not ZANC.is_file():
    raise SystemExit(f"Zan compiler not found: {ZANC}")
OUT = ROOT / "build/qa-archive"
SOURCE, TARGET = "原稿.xmind", "已编辑.xmin"
BLOB = "resources/资料/大附件 🌏.bin"
IMAGE = "resources/東京 café.png"
LIMIT = 64 * 1024 * 1024
CASES = ("large", "mixed", "legacy", "limit", "oversize", "write-limit", "bad-json",
         "marker", "control-point", "callouts")
REJECTIONS = {
    "oversize": f"Archive entry exceeds 64 MB safety limit: {BLOB}",
    "write-limit": "Missing archive data or entry exceeds 64 MB: resources/oversize.bin",
    "bad-json": "Missing rootTopic in content.json",
}
XML = """<?xml version="1.0" encoding="UTF-8"?>
<xmap-content xmlns="urn:xmind:xmap:xmlns:content:2.0" version="2.0">
 <sheet id="old"><title>旧画布</title><topic id="xml"><title>旧版 XML</title>
 <notes><plain>旧备注</plain></notes>
 <children><topics type="attached"><topic id="xml-child"><title>旧分支</title></topic></topics></children>
 </topic></sheet>
</xmap-content>""".encode()


def digest(data):
    return hashlib.sha256(data).hexdigest()


def file_hash(path):
    with path.open("rb") as f:
        return hashlib.file_digest(f, "sha256").hexdigest()


def encode(obj):
    return json.dumps(obj, ensure_ascii=False, indent=2).encode()


def decode(data):
    def unique(pairs):
        obj = {}
        for key, value in pairs:
            if key in obj:
                raise ValueError(f"duplicate JSON key {key!r}")
            obj[key] = value
        return obj

    return json.loads(data, object_pairs_hook=unique)


def compile_probe(run, env):
    sources = sorted((ROOT / "packages/Zan.MindMap/src").rglob("*.zan"))
    sources.append(ROOT / "qa/ArchiveRoundtrip.zan")
    exe = run / "archive.exe"
    command = [str(ZANC), *(p.as_posix() for p in sources), "--auto-stdlib", "-O2", "-o", exe.name]
    inputs = {str(p): file_hash(p) for p in [ZANC, *sources, Path(__file__).resolve()]}
    with (run / "compile.log").open("wb") as log:
        subprocess.run(command, cwd=run, env=env, stdout=log, stderr=subprocess.STDOUT,
                       check=True, timeout=240)
    if any(file_hash(Path(p)) != value for p, value in inputs.items()):
        raise RuntimeError("Build inputs changed during compilation")
    (run / "build.json").write_bytes(encode({
        "command": command, "python": sys.version, "sha256": inputs, "exe_sha256": file_hash(exe),
    }))
    return exe


def zen(case):
    root = {
        "id": "root", "title": "原稿 ZEN 🗺", "vendorTopic": [None, True, 7, {"字": "α"}],
        "notes": {"plain": {"content": "原备注", "lang": "zh"}, "vendorNote": "保留"},
        "image": {"src": "xap:" + IMAGE, "width": 1, "height": 1, "vendorCrop": {"x": 0}},
        "style": {"id": "s", "vendorStyle": True,
                  "properties": {"svg:fill": "#abcdef", "vendorColor": "cyan"}},
        "markers": [{"markerId": "priority-1"}],
        "children": {
            "attached": [{"id": "link", "title": "附件", "href": "xap:" + BLOB, "vendorLink": 5}],
            "detached": [{"id": "free", "title": "自由", "position": {"x": 2, "y": -3, "unit": "px"}}],
            "vendorGroup": [{"id": "hidden", "title": "未知组"}],
        },
    }
    rel = {
        "id": "r", "end1Id": "root", "end2Id": "link", "vendorRel": 1,
        "style": {"properties": {"line-color": "#123456", "line-pattern": "solid", "vendorLine": 2}},
        "controlPoints": {"0": {"x": 3, "y": 4}, "1": {"x": 5, "y": 6}},
    }
    if case == "marker":
        root["markers"][0]["vendorMarker"] = {"label": "高"}
    if case == "control-point":
        rel["controlPoints"]["0"]["vendorCurve"] = "smooth"
    if case == "callouts":
        root["children"]["callout"] = [{"id": "c1", "title": "第一"}, {"id": "c2", "title": "第二"}]
    return [
        {"id": "a", "title": "非活动页", "theme": {"id": "light"},
         "rootTopic": {"id": "other", "title": "不应改动"}},
        {"id": "b", "title": "活动页", "rootTopic": root, "relationships": [rel],
         "theme": {"id": "custom", "vendorTheme": 42}, "vendorSheet": {"rev": 3}},
    ]


def fixture(case, path):
    if case == "legacy":
        # Independent expectation for conversion of the XML above.
        sheets = [{"id": "old", "title": "旧画布", "rootTopic": {
            "id": "xml", "title": "旧版 XML", "notes": {"plain": {"content": "旧备注"}},
            "children": {"attached": [{"id": "xml-child", "title": "旧分支"}]},
        }}]
        files = {"content.xml": XML, "attachments/旧附件.dat": bytes(range(256))}
        meta = manifest = None
    else:
        sheets = zen(case)
        meta = {"activeSheetId": "b", "creator": {"name": "QA", "vendorId": 23}, "vendorMeta": [1, None]}
        if case == "large":
            blob = random.Random(20261219).randbytes(16 * 1024 * 1024 + 37)
        elif case == "mixed":
            blob = bytes(range(256)) * 32768
        elif case in ("limit", "oversize"):
            blob = bytes(range(256)) * (LIMIT // 256) + (b"!" if case == "oversize" else b"")
        else:
            blob = bytes(range(256))
        files = {}
        if case in ("mixed", "bad-json"):
            files["content.xml"] = XML  # First ZIP member, with a conflicting sheet and title.
        files.update({
            "content.json": encode([{"id": "invalid"}] if case == "bad-json" else sheets),
            "metadata.json": encode(meta),
            BLOB: blob,
            IMAGE: base64.b64decode("iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mNk+A8AAQUBAScY42YAAAAASUVORK5CYII="),
            "vendor/данные/e\u0301.dat": b"\x00\xffvendor",
            "vendor/empty": b"",
        })
        entries = {key: {"vendorDescriptor": i} for i, key in enumerate(files)}
        entries[BLOB]["media-type"] = "application/octet-stream"
        del entries["vendor/empty"]  # Present but unlisted.
        entries["gone.bin"] = {"stale": True}
        manifest = {"file-entries": entries, "vendorManifest": {"version": 9}}
        files["manifest.json"] = encode(manifest)

    with ZipFile(path, "x") as z:
        for key, data in files.items():
            method = ZIP_STORED if key == IMAGE else ZIP_DEFLATED
            z.writestr(ZipInfo(key), data, compress_type=method)
    return sheets, meta, manifest, {k: digest(v) for k, v in files.items()}


def compare(errors, path, expected, actual):
    """Collect all differences, including missing keys, nulls, array lengths and value types."""
    if isinstance(expected, dict) and isinstance(actual, dict):
        for key in sorted(expected.keys() | actual.keys()):
            if key not in actual:
                errors.append(f"{path}.{key} missing")
            elif key not in expected:
                errors.append(f"{path}.{key} unexpected")
            else:
                compare(errors, f"{path}.{key}", expected[key], actual[key])
    elif isinstance(expected, list) and isinstance(actual, list):
        if len(expected) != len(actual):
            errors.append(f"{path} length {len(expected)} -> {len(actual)}")
        for i, (a, b) in enumerate(zip(expected, actual)):
            compare(errors, f"{path}[{i}]", a, b)
    elif expected != actual or isinstance(expected, bool) != isinstance(actual, bool):
        errors.append(f"{path}: {expected!r} -> {actual!r}")


def inspect_zip(path, errors):
    hashes, documents = {}, {}
    with ZipFile(path) as z, path.open("rb") as raw:
        for member in z.infolist():
            name = member.filename
            if name in hashes:
                errors.append(f"{path.name} duplicate ZIP member {name}")
            if not name.isascii():
                raw.seek(member.header_offset)
                header = raw.read(30)
                flags = struct.unpack_from("<H", header, 6)[0]
                if not (member.flag_bits & flags & 0x800):
                    errors.append(f"{path.name} missing UTF-8 flag for {name}")
            with z.open(member) as stream:
                hashes[name] = hashlib.file_digest(stream, "sha256").hexdigest()
            if name in ("content.json", "metadata.json", "manifest.json"):
                documents[name] = decode(z.read(member))
    return hashes, documents


def verify(folder, case, result, expected):
    errors = result["errors"]
    sheets, meta, manifest, original = expected
    legacy = case == "legacy"
    if legacy:
        compare(errors, "overwrite refusal", "XMind 8 原稿受保护，请另存为新的 ZEN 文件",
                (folder / "protection.txt").read_text("utf-8"))
    saved, docs = inspect_zip(folder / TARGET, errors)
    result["saved_entries"] = saved
    primary = {"content.json", "metadata.json", "manifest.json"}
    resources = {k: v for k, v in original.items() if k not in primary and not (legacy and k == "content.xml")}
    compare(errors, "saved resources", resources, {k: v for k, v in saved.items() if k not in primary})
    descriptors = {} if legacy else manifest["file-entries"]
    wanted = {} if legacy else copy.deepcopy(manifest)
    wanted["file-entries"] = {k: descriptors.get(k, {}) for k in [*resources, "content.json", "metadata.json"]}
    compare(errors, "manifest", wanted, docs["manifest.json"])
    saved_meta = ({"activeSheetId": "old", "creator": {"name": "ZanMind", "version": "1.0.0"}}
                  if legacy else meta)
    compare(errors, "metadata", saved_meta, docs["metadata.json"])

    active = 0 if legacy else 1
    edited = copy.deepcopy(sheets)
    root = edited[active]["rootTopic"]
    root["title"] = "已编辑 · 東京 🌏"
    root["notes"]["plain"]["content"] = "新备注\n第二行"
    for stage, content, hashes in (("first", sheets, original), ("saved", edited, saved), ("second", edited, saved)):
        if stage == "saved":
            observed = docs["content.json"]
        else:
            state = decode((folder / f"{stage}.json").read_bytes())
            observed = decode((folder / f"{stage}-content.json").read_bytes())
            item = content[active]["rootTopic"]
            old = legacy and stage == "first"
            model = {"format": "xmind-8" if old else "xmind-zen", "active": active,
                     "id": item["id"], "title": item["title"], "note": item["notes"]["plain"]["content"],
                     "sha256": {k: v for k, v in hashes.items()
                                if k not in ("content.json", "metadata.json") and not (old and k == "content.xml")}}
            if not old:
                model["metadata"] = saved_meta
            compare(errors, stage, model, state)
        if legacy:
            # XML has no ZEN theme. Check the generated theme and its stability separately.
            theme = observed[0].pop("theme")
            compare(errors, stage + ".theme.id", "classic-light", theme["id"])
            if stage == "first":
                first_theme = theme
            else:
                compare(errors, stage + ".theme", first_theme, theme)
        compare(errors, stage + ".content", content, observed)


def run_case(case, folder, exe, env, result):
    folder.mkdir()
    source = folder / SOURCE
    expected = fixture(case, source)
    errors = result["errors"]
    result["source_sha256"] = file_hash(source)
    result["input_entries"], _ = inspect_zip(source, errors)
    compare(errors, "fixture", expected[3], result["input_entries"])
    mode = case if case in ("legacy", "write-limit") else "zen"
    if case in ("oversize", "bad-json"):
        mode = "reject"
    try:
        with (folder / "probe.log").open("wb") as log:
            proc = subprocess.run([exe, mode], cwd=folder, env=env, stdout=log, stderr=subprocess.STDOUT,
                                  timeout=180)
        result["returncode"] = proc.returncode
    finally:
        compare(errors, "source after probe", result["source_sha256"], file_hash(source))
    if proc.returncode:
        errors.append(f"probe exit {proc.returncode}, see probe.log")
    if case in REJECTIONS:
        compare(errors, "output created", False, (folder / TARGET).exists())
        result["rejection"] = (folder / "rejection.txt").read_text("utf-8")
        compare(errors, "rejection", REJECTIONS[case], result["rejection"])
    else:
        verify(folder, case, result, expected)


def main():
    sys.stdout.reconfigure(errors="backslashreplace")
    OUT.mkdir(parents=True, exist_ok=True)
    run = Path(tempfile.mkdtemp(prefix="run-", dir=OUT))
    print(run, flush=True)
    cache = run / "rt_cache"
    cache.mkdir()
    env = dict(os.environ, TEMP=str(run), TMP=str(run), LOCALAPPDATA=str(run),
               ZAN_RUNTIME_CACHE_DIR=str(cache))
    exe = compile_probe(run, env)
    results = {}
    for case in CASES:
        result = results[case] = {"errors": []}
        try:
            run_case(case, run / case, exe, env, result)
        except Exception as exc:
            result["errors"].append(f"{type(exc).__name__}: {exc}")
        print("FAIL" if result["errors"] else "PASS", case, flush=True)
        for error in result["errors"]:
            print(" ", error, flush=True)
        (run / "results.json").write_bytes(encode(results))
    failures = sum(bool(r["errors"]) for r in results.values())
    print(f"{len(results) - failures} passed, {failures} failed")
    return int(failures != 0)


if __name__ == "__main__":
    raise SystemExit(main())

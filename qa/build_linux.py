"""Build ZanMind with Windows zanc and link a dynamic glibc ELF in WSL Ubuntu."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import subprocess
import tempfile


PROJECT = Path(__file__).resolve().parents[1]
DEFAULT_SDK = PROJECT.parent / "zan-lang"
BASE = PROJECT / "build/linux-delivery"
HTML = PROJECT / "src/ZanMindApp.html"


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def resolve_sdk(root):
    """Keep the compiler and runtime sources from the same layout."""
    icons = root / "packages/Zan.Gui/src/Zan/Gui/icons/tabler.json"
    if not icons.is_file() or not (root / "stdlib").is_dir():
        raise ValueError(f"Expected stdlib and Zan.Gui icons under {root}")
    for layout, compiler, sources in (("candidate", "toolchain/zanc.exe", root),
                                      ("development", "build/zanc.exe", root / "src")):
        if ((root / compiler).is_file() and (sources / "runtime/Core/CoreAbi.zan").is_file()
                and (sources / "accel/HwCpu.zan").is_file()):
            return layout, root / compiler, sources, icons
    raise ValueError(f"Expected toolchain/zanc.exe + runtime + accel or "
                     f"build/zanc.exe + src/runtime + src/accel under {root}")


def inputs(zanc, icons):
    files = [zanc, HTML, icons]
    for folder in ("packages/Zan.MindMap/src", "packages/Zan.Gui.MindMap/src", "src"):
        files.extend(sorted((PROJECT / folder).rglob("*.zan")))
    return {path.as_posix(): sha(path) for path in files}


def build():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--sdk-root", type=Path, default=DEFAULT_SDK,
                        help="Zan candidate SDK or development tree (default: sibling zan-lang)")
    parser.add_argument("--auto-renderer", action="store_true",
                        help="Keep SDK auto rendering instead of compiling for CPU only")
    args = parser.parse_args()
    if os.name != "nt":
        raise SystemExit("Run with Windows Python from the ZanMind checkout")
    sdk = args.sdk_root.resolve()
    try:
        layout, zanc, src, icons = resolve_sdk(sdk)
    except ValueError as exc:
        parser.error(str(exc))
    BASE.mkdir(parents=True, exist_ok=True)
    out = Path(tempfile.mkdtemp(prefix="dynamic-", dir=BASE)).resolve()
    print(out, flush=True)
    env = {k: v for k, v in os.environ.items() if not k.upper().startswith(("ZAN_", "ZANMIND_"))}
    env.update(ZAN_BUILD_CACHE="0", ZAN_RUNTIME_SRC=(src / "runtime").as_posix(),
               ZAN_ACCEL_SRC=(src / "accel").as_posix(), ZAN_STDLIB_DIR=(sdk / "stdlib").as_posix())
    for name in ("ZAN_RUNTIME_CACHE_DIR", "ZAN_CACHE_DIR", "TEMP", "TMP", "LOCALAPPDATA"):
        path = out / name
        path.mkdir()
        env[name] = path.as_posix()
    before = inputs(zanc, icons)
    version = sdk / "VERSION"
    candidate = sdk / "sdk-bootstrap-candidate.json"
    manifest = {"inputs": before, "runtime_cache": env["ZAN_RUNTIME_CACHE_DIR"], "commands": [],
                "sdk": {"root": sdk.as_posix(), "layout": layout,
                        "version": version.read_text(encoding="utf-8-sig").strip() if version.is_file() else None,
                        "manifest_sha256": sha(candidate) if candidate.is_file() else None,
                        "runtime": env["ZAN_RUNTIME_SRC"], "accel": env["ZAN_ACCEL_SRC"],
                        "stdlib": env["ZAN_STDLIB_DIR"]},
                "renderer": "auto" if args.auto_renderer else "cpu-only",
                "script_sha256": sha(Path(__file__))}

    def save():
        (out / "build.json").write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")

    def run(label, *cmd):
        print(label, flush=True)
        entry = {"step": label, "argv": list(map(str, cmd))}
        manifest["commands"].append(entry)
        save()
        log = out / (label + ".log")
        with log.open("wb") as stream:
            proc = subprocess.run(cmd, cwd=out, env=env, stdout=stream, stderr=subprocess.STDOUT,
                                  stdin=subprocess.DEVNULL, timeout=900)
        entry["exit"] = proc.returncode
        save()
        if proc.returncode:
            raise SystemExit(f"{label} failed: {log}\n{log.read_text(errors='replace')[-2400:]}")

    target = ["--target", "linux-x64"]
    runtime = out / "runtime"
    run("runtime", zanc, *target, "--precompile-runtime", runtime.as_posix())
    for line in (runtime / "zan-runtime.sha256").read_text().splitlines()[1:]:
        checksum, name = line.split()
        if sha(runtime / name) != checksum:
            raise SystemExit(f"Runtime checksum mismatch: {name}")
    sources = [path for path in before if path.endswith(".zan")]
    defines = [] if args.auto_renderer else ["-D", "ZAN_GUI_CPU_ONLY"]
    run("compile", zanc, *sources, "--auto-stdlib", "--pkg-dir", (sdk / "packages").as_posix(),
        *target, *defines, "--publish", "-c",
        "--embed", HTML.as_posix() + "=ZanMindApp.html",
        "--embed", icons.as_posix() + "=icons/tabler.json", "-o", (out / "ZanMind.o").as_posix())
    if inputs(zanc, icons) != before:
        raise SystemExit("Project inputs changed during compilation. Rerun in a fresh output directory.")
    # RuntimeLocator uses io_mt for async applications. Follow NativeLinker's
    # native POSIX allocator wrapping, without the cross-musl startup files.
    units = ["zanc2_zanrt_core.o", "zanrt_io_mt.o", "zanrt_sync.o", "zanrt_file.o",
             "zan_inflate.o", "zanrt_mem.o", "libzantimer.a", "libzancrash.a", "libzancrypto.a"]
    objects = ["ZanMind.o", *("runtime/" + unit for unit in units)]
    manifest["linked_inputs"] = {name: sha(out / name) for name in objects}
    wsl = ["wsl.exe", "-d", "Ubuntu", "--exec", "env", "-i", "PATH=/usr/bin:/bin",
           "LC_ALL=C.UTF-8", "unshare", "-Urn", "sh", "-ec",
           'export TMPDIR="$PWD/TMP" HOME="$PWD/LOCALAPPDATA" '
           'ZAN_RUNTIME_CACHE_DIR="$PWD/ZAN_RUNTIME_CACHE_DIR"; exec "$@"', "link"]
    run("link", *wsl, "gcc", "-pie", "-Wl,--gc-sections,-z,relro,-z,now,-z,noexecstack",
        "-Wl,--wrap=malloc,--wrap=free,--wrap=calloc,--wrap=realloc", "-Wl,-Map=ZanMind.map",
        "-o", "ZanMind", *objects, "-pthread", "-lm", "-ldl")
    run("elf", *wsl, "readelf", "-hlWd", "ZanMind")
    headers = (out / "elf.log").read_text()
    if "INTERP" not in headers or "libc.so.6" not in headers or "X86-64" not in headers:
        raise SystemExit("Expected a dynamic glibc x86-64 ELF")
    if any(sha(out / path) != value for path, value in manifest["linked_inputs"].items()):
        raise SystemExit("A link input changed")
    manifest["sha256"] = sha(out / "ZanMind")
    save()
    print(out / "ZanMind", manifest["sha256"])


if __name__ == "__main__":
    build()

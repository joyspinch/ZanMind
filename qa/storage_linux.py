"""Run with unshare -Ur -m python3 qa/storage_linux.py build/mindmap-musl."""
import json
import os
from pathlib import Path
import random
import stat
import subprocess
import sys
import tempfile
import zipfile


def test_destination_protection(exe):
    failures = []
    for mode in ("--save-worker", "--save-as-worker", "--create-worker"):
        cases = ("new",) if mode == "--create-worker" else ("private", "readonly", "link")
        for case in cases:
            with tempfile.TemporaryDirectory(prefix="zanmind-mode-") as tmp:
                root = Path(tmp)
                original = root / "共享.xmind"
                content = b'[{"id":"s","rootTopic":{"id":"r","title":"old"}}]'
                original.write_bytes(content)
                target = original if mode == "--save-worker" else root / "唯一.xmind"
                if case == "link":
                    backing = root / "backing"
                    backing.write_bytes(content)
                    target.unlink(missing_ok=True)
                    target.symlink_to(backing.name)
                elif case != "new":
                    target.write_bytes(content)
                    target.chmod(0o400 if case == "readonly" else 0o600)
                (root / "go").touch()
                run = subprocess.run([exe, mode, "edited"], cwd=root, timeout=15,
                                     capture_output=True, umask=0o022)
                bits = stat.S_IMODE(target.lstat().st_mode)
                result = f"{mode} {case} exit={run.returncode} mode={bits:04o}"
                ok = not list(root.glob(".zanmind-*.tmp"))
                if target != original:
                    ok &= original.read_bytes() == content
                if case == "link":
                    ok &= (run.returncode == 3 and target.is_symlink()
                           and os.readlink(target) == backing.name and backing.read_bytes() == content)
                elif case == "readonly":
                    ok &= run.returncode == 3 and bits == 0o400 and target.read_bytes() == content
                else:
                    ok &= run.returncode == 0 and bits == 0o600 and target.is_file() and not target.is_symlink()
                    if ok:
                        with zipfile.ZipFile(target) as archive:
                            ok &= archive.testzip() is None
                            ok &= json.loads(archive.read("content.json"))[0]["rootTopic"]["title"] == "edited"
                print("PASS" if ok else "FAIL", result, run.stdout.decode().strip(), flush=True)
                if not ok:
                    failures.append(result)
    assert not failures, failures


def test_occupied_name(exe):
    # A dangling symlink occupies the directory entry even though stat reports ENOENT.
    with tempfile.TemporaryDirectory(prefix="zanmind-create-") as tmp:
        root = Path(tmp)
        original = root / "共享.xmind"
        content = b'[{"id":"s","rootTopic":{"id":"r","title":"old"}}]'
        original.write_bytes(content)
        (root / "go").touch()
        target = root / "唯一.xmind"
        target.symlink_to("missing")
        for mode in ("--save-as-worker", "--create-worker"):
            run = subprocess.run([exe, mode, "blocked"], cwd=root, timeout=15, capture_output=True)
            assert run.returncode == 3, (mode, run.returncode, run.stdout, run.stderr)
            assert target.is_symlink() and os.readlink(target) == "missing" and not target.exists()
            assert original.read_bytes() == content and not list(root.glob(".zanmind-*.tmp"))
            print("PASS preserved occupied name and original", mode)


def test_full_disk(exe):
    # Limit the entire filesystem and the test allocation independently.
    limit = 1024 * 1024
    with tempfile.TemporaryDirectory(prefix="zanmind-space-") as tmp:
        root = Path(tmp)
        subprocess.run(["mount", "-t", "tmpfs", "-o", f"size={limit},nodev,nosuid", "tmpfs", tmp], check=True)
        try:
            stats = os.statvfs(root)
            if not root.is_mount() or stats.f_blocks * stats.f_frsize > limit:
                raise RuntimeError("Expected an isolated 1 MiB tmpfs")
            note = random.Random(7).randbytes(32768).hex()
            original = json.dumps([{"id": "s", "rootTopic": {"id": "r", "title": "old",
                "notes": {"plain": {"content": note}}}}]).encode()
            path = root / "共享.xmind"
            path.write_bytes(original)
            (root / "go").touch()
            filler = root / "filler"
            for blocks in (0, 1):
                stats = os.statvfs(root)
                count = (stats.f_bavail - blocks) * stats.f_frsize
                if count <= 0 or count > limit:
                    raise RuntimeError("Unexpected filesystem size")
                filler.write_bytes(b"x" * count)
                assert os.statvfs(root).f_bavail == blocks
                run = subprocess.run([exe, "--save-worker", "blocked"], cwd=root, timeout=15, capture_output=True)
                assert run.returncode == 3, (run.returncode, run.stdout, run.stderr)
                assert path.read_bytes() == original and not list(root.glob(".zanmind-*.tmp"))
                print("PASS preserved original and dirty state with", blocks, "free blocks", run.stdout.decode().strip())
                filler.unlink()
            subprocess.run([exe, "--save-worker", "retry"], cwd=root, timeout=15, check=True)
            with zipfile.ZipFile(path) as archive:
                assert archive.testzip() is None
                topic = json.loads(archive.read("content.json"))[0]["rootTopic"]
                assert topic["title"] == "retry" and topic["notes"]["plain"]["content"] == note
            print("PASS save after freeing space")
        finally:
            subprocess.run(["umount", tmp], check=True)


if __name__ == "__main__":
    if not __debug__:
        raise RuntimeError("Assertions must be enabled")
    binary = Path(sys.argv[1]).resolve(strict=True)
    test_destination_protection(binary)
    test_occupied_name(binary)
    test_full_disk(binary)

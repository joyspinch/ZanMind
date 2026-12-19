"""Count handles in one writer after completed conflict and retry pairs."""
import ctypes as ct
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import time

sys.path.insert(0, str(Path(__file__).resolve().parent))
from verify_delivery import require, sha


def handles(child):
    if os.name == 'nt':
        kernel = ct.WinDLL('kernel32', use_last_error=True)
        count = ct.c_ulong()
        if not kernel.GetProcessHandleCount(ct.c_void_p(int(child._handle)), ct.byref(count)):
            raise ct.WinError(ct.get_last_error())
        return count.value
    return len(os.listdir(f'/proc/{child.pid}/fd'))


def run(binary):
    digest = sha(binary)
    counts = {}
    with tempfile.TemporaryDirectory(prefix='stage-lifetime-') as tmp:
        root = Path(tmp)
        (root / 'stage-lifetime-fixture').touch(exist_ok=False)
        with subprocess.Popen([binary], cwd=root, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as child:
            try:
                for i in (5, 105, 205, 305, 405):
                    deadline = time.monotonic() + 60
                    while not (root / f'ready-{i}').exists():
                        if child.poll() is not None:
                            raise RuntimeError((child.returncode, child.communicate()))
                        require(time.monotonic() < deadline, f'Writer stalled before pair {i}')
                        time.sleep(.01)
                    require(not list(root.glob('.zanmind-*.tmp')), 'Unchanged staging file left behind')
                    require((root / 'stage-document.xmind').read_bytes() == bytes([65 + i % 26, 10]),
                            'Unexpected on-disk document')
                    samples = []
                    for _ in range(5):
                        time.sleep(.02)
                        samples.append(handles(child))
                    counts[i] = samples
                    (root / f'resume-{i}').touch(exist_ok=False)
                out, err = child.communicate(timeout=10)
                require(not out and not err and child.returncode == 0, (child.returncode, out, err))
            finally:
                if child.poll() is None:
                    child.kill()
    require(sha(binary) == digest, 'Changed binary')
    medians = [sorted(samples)[2] for samples in counts.values()]
    passed = min(medians) > 0 and max(medians) <= medians[0]
    print(json.dumps(dict(platform=sys.platform, sha256=digest, pid=child.pid, pairs=405,
                          warmup=5, samples=counts, medians=medians, passed=passed), indent=2))
    return int(not passed)


if __name__ == '__main__':
    sys.exit(run(Path(sys.argv[1]).resolve(strict=True)))

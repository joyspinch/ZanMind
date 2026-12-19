"""Change document permissions after the staged sibling has been flushed."""
import argparse
import json
import os
from pathlib import Path
import stat
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_interruption import wait_staged
from storage_metadata_late import identity, require
from storage_sharing import ACL, access_list
from verify_delivery import sha


def windows_acl(folder, action):
    # Only operate on the fixture in the child working directory. Keep SIDs out of the report.
    script = r"""
    $ErrorActionPreference = 'Stop'
    $target = Join-Path $PWD 'document.xmind'
    if ($env:QA_ACTION -eq 'protect') {
        $who = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl = [Security.AccessControl.FileSecurity]::new()
        $acl.SetAccessRuleProtection($true, $false)
        $acl.SetAccessRule([Security.AccessControl.FileSystemAccessRule]::new($who, 'FullControl', 'Allow'))
        [IO.FileSystemAclExtensions]::SetAccessControl([IO.FileInfo]::new($target), $acl)
    }
    function Get-DocumentAcl([string]$File) {
        $acl = Get-Acl -LiteralPath $File
        return $acl.GetSecurityDescriptorSddlForm('Owner,Access')
    }
    if ($env:QA_ACTION -eq 'check-stage') {
        $stage = @(Get-ChildItem -Force -Filter '.zanmind-*.tmp')
        if ($stage.Count -ne 1 -or (Get-DocumentAcl $stage[0].FullName) -cne (Get-DocumentAcl $target)) {
            throw 'Staged owner or DACL differs from original'
        }
    }
    Get-DocumentAcl $target
    """
    return subprocess.run(['pwsh', '-NonInteractive', '-NoProfile', '-Command', script],
                          cwd=folder, env=dict(os.environ, QA_ACTION=action), timeout=5,
                          capture_output=True, check=True).stdout.strip()


def permissions(path):
    if os.name == 'nt':
        return windows_acl(path.parent, 'read')
    info = path.stat()
    acl = os.getxattr(path, ACL) if ACL in os.listxattr(path) else None
    return info.st_uid, info.st_gid, stat.S_IMODE(info.st_mode), acl


def exercise(binary, change):
    with tempfile.TemporaryDirectory(prefix='late-acl-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        if os.name != 'nt':
            target.chmod(0o600)
            if change == 'remove':
                os.setxattr(target, ACL, access_list(65533))
        attempts = []
        for attempt in range(2 if os.name == 'nt' else 1):
            before = permissions(target)
            with subprocess.Popen([binary], cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE) as proc:
                try:
                    stage = wait_staged(proc, folder, set())
                    if os.name == 'nt':
                        require(windows_acl(folder, 'check-stage') == before, 'Wrong initial ACL')
                        if not attempt:
                            windows_acl(folder, 'protect')
                    else:
                        require(ACL not in os.listxattr(stage), 'Stage has a named access list')
                        if change == 'remove':
                            os.removexattr(target, ACL)
                        else:
                            os.setxattr(target, ACL, access_list(65533))
                    latest = permissions(target)
                    require((before == latest) == bool(attempt), 'ACL mutation not applied')
                    protected = identity(target)
                    (folder / 'continue').touch(exist_ok=False)
                    out, err = proc.communicate(timeout=10)
                finally:
                    if proc.poll() is None:
                        proc.kill()
            require(not err and not any(folder.glob('.zanmind-*.tmp')), 'Diagnostic or stale staging file')
            require(permissions(target) == latest, 'New permissions lost')
            if os.name == 'nt' and not attempt:
                require(proc.returncode == 6 and '无法写入或保留文件权限'.encode() in out
                        and identity(target) == protected, 'Changed DACL should prevent publication')
            else:
                require(proc.returncode == 0 and not out and target.read_bytes() == b'edited', 'Commit failed')
            attempts.append(dict(exit=proc.returncode, sha256=sha(target), latest_permissions_preserved=True))
            for marker in ('staged', 'continue'):
                (folder / marker).unlink()
        return attempts


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path)
    binary = parser.parse_args().binary.resolve(strict=True)
    expected = sha(binary)
    cases = {change: exercise(binary, change) for change in (['protect'] if os.name == 'nt' else ['add', 'remove'])}
    require(sha(binary) == expected, 'Binary changed')
    print(json.dumps(dict(platform=sys.platform, sha256=expected, cases=cases), indent=2))

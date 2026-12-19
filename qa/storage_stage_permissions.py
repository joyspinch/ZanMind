"""Change only the permissions of the writer's own disposable sibling after flush."""
import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile

sys.path.insert(0, str(Path(__file__).resolve().parent))
from storage_interruption import wait_staged
from storage_metadata_late import identity, require
from storage_sharing import ACL, access_list
from verify_delivery import sha


def security(path, protect=False):
    if os.name != 'nt':
        info = path.stat()
        acl = os.getxattr(path, ACL) if ACL in os.listxattr(path) else b''
        return [info.st_uid, info.st_gid, info.st_mode, hashlib.sha256(acl).hexdigest()]
    script = r"""
    $ErrorActionPreference = 'Stop'
    $file = Get-Item -LiteralPath $env:QA_FIXTURE -Force
    if ($env:QA_PROTECT -eq '1') {
        $who = [Security.Principal.WindowsIdentity]::GetCurrent().User
        $acl = [Security.AccessControl.FileSecurity]::new()
        $acl.SetAccessRuleProtection($true, $false)
        $acl.SetAccessRule([Security.AccessControl.FileSystemAccessRule]::new($who, 'FullControl', 'Allow'))
        [IO.FileSystemAclExtensions]::SetAccessControl($file, $acl)
    }
    (Get-Acl -LiteralPath $file.FullName).GetSecurityDescriptorSddlForm('Owner,Access')
    """
    result = subprocess.run(['pwsh', '-NoProfile', '-NonInteractive', '-Command', script],
                            env=dict(os.environ, QA_FIXTURE=str(path), QA_PROTECT=str(int(protect))),
                            timeout=6, capture_output=True, check=True)
    require(result.stdout.strip() and not result.stderr, 'Missing fixture DACL')
    return hashlib.sha256(result.stdout.strip()).hexdigest()


def exercise(binary, change, conflict):
    with tempfile.TemporaryDirectory(prefix='stage-permissions-') as tmp:
        folder = Path(tmp)
        target = folder / 'document.xmind'
        target.write_bytes(b'original')
        initial = security(target)
        options = dict(cwd=folder, stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        with subprocess.Popen([binary], **options) as writer:
            try:
                stage = wait_staged(writer, folder, set())
                original = identity(stage)
                before = security(stage)
                if change == 'mode':
                    stage.chmod(0o640)
                elif change == 'acl':
                    os.setxattr(stage, ACL, access_list(65533))
                    stage.chmod(0o600)  # retain the named entry with a zero group mask
                after = security(stage, protect=change == 'dacl')
                changed = identity(stage)
                require(before != after and all(original[k] == changed[k] for k in
                        ('inode', 'links', 'mtime', 'sha256')), 'Fixture did not isolate permission changes')
                if change == 'acl':
                    require(changed['mode'] == original['mode'], 'Mode should be identical')
                if conflict:
                    target.write_bytes(b'external')
                protected = identity(target)
                (folder / 'continue').touch(exist_ok=False)
                out, err = writer.communicate(timeout=10)
                require(not err, err)
            finally:
                if writer.poll() is None:
                    writer.kill()

        def retained():
            return stage.is_file() and identity(stage) == changed and security(stage) == after

        result = dict(kind=change, conflict=conflict, exit=writer.returncode, diagnostic=out.decode(),
                      original_intact=identity(target) == protected and security(target) == initial,
                      staged=changed, permissions_before=before, permissions_after=after,
                      retained=retained(), retry=None)
        if writer.returncode == 5 and not out and result['original_intact'] and result['retained']:
            if conflict:
                target.write_bytes(b'original')
            (folder / 'staged').unlink()
            retry = subprocess.run([binary], timeout=10, **options)
            require(retry.returncode == 0 and not retry.stdout and not retry.stderr and retained()
                    and target.read_bytes() == b'edited' and security(target) == initial
                    and set(folder.glob('.zanmind-*.tmp')) == {stage}, 'Incorrect retry')
            result['retry'] = retry.returncode
        return result


if __name__ == '__main__':
    program = Path(sys.argv[1]).resolve(strict=True)
    expected = sha(program)
    changes = ('dacl',) if os.name == 'nt' else ('mode', 'acl')
    cases = [exercise(program, k, conflict) for k in changes for conflict in (False, True)]
    require(sha(program) == expected, 'Changed binary')
    passed = all(c['retry'] == 0 for c in cases)
    print(json.dumps(dict(platform=sys.platform, sha256=expected, passed=passed, cases=cases), indent=2))
    sys.exit(int(not passed))

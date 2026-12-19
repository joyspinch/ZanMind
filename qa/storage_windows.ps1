# Local NTFS only. Change permissions exclusively on newly generated test files.
param([Parameter(Mandatory)][string]$Exe)
$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $false
if (!$IsWindows) { throw 'Requires Windows' }
$binary = (Resolve-Path -LiteralPath $Exe).Path
$hash = (Get-FileHash -LiteralPath $binary).Hash
$who = [Security.Principal.WindowsIdentity]::GetCurrent().User
$base = Join-Path $PSScriptRoot '../build/test_artifacts'
$root = (New-Item -ItemType Directory -Path (Join-Path $base ('acl-' + [guid]::NewGuid().ToString('N')))).FullName
Write-Output "$root $hash"
function Set-TestProtection([string]$Path, [string]$Case) {
    $acl = [Security.AccessControl.FileSecurity]::new()
    $acl.SetAccessRuleProtection($Case -ne 'explicit', $false)
    $acl.SetAccessRule([Security.AccessControl.FileSystemAccessRule]::new($who, 'FullControl', 'Allow'))
    if ($Case -eq 'denied') {
        $acl.AddAccessRule([Security.AccessControl.FileSystemAccessRule]::new($who, 'WriteData', 'Deny'))
    }
    [IO.FileSystemAclExtensions]::SetAccessControl([IO.FileInfo]::new($Path), $acl)
    $actual = Get-Acl -LiteralPath $Path
    if ($actual.AreAccessRulesProtected -ne ($Case -ne 'explicit') -or
        !($actual.Access | Where-Object { !$_.IsInherited -and $_.AccessControlType -eq 'Allow' })) {
        throw "Missing test ACL for $Case"
    }
    if ($Case -eq 'denied') {
        try {
            $handle = [IO.File]::Open($Path, 'Open', 'Write', 'ReadWrite')
            $handle.Dispose()
            throw 'Test ACL did not block writes'
        } catch [UnauthorizedAccessException] { }
    }
}
function Get-TestSecurity([string]$Path) {
    (Get-Acl -LiteralPath $Path).GetSecurityDescriptorSddlForm('Owner,Access')
}
function Test-EditedArchive([string]$Path) {
    $zip = [IO.Compression.ZipFile]::OpenRead($Path)
    try {
        $reader = [IO.StreamReader]::new($zip.GetEntry('content.json').Open())
        try { return (($reader.ReadToEnd() | ConvertFrom-Json)[0].rootTopic.title -ceq 'edited') }
        finally { $reader.Dispose() }
    } finally { $zip.Dispose() }
}
$failures = 0
foreach ($mode in '--save-worker','--save-as-worker') {
    foreach ($case in 'inherited','explicit','protected','denied') {
        $folder = New-Item -ItemType Directory -Path (Join-Path $root "$mode-$case")
        $source = Join-Path $folder '共享.xmind'
        $target = if ($mode -eq '--save-worker') { $source } else { Join-Path $folder '唯一.xmind' }
        $text = '[{"id":"s","rootTopic":{"id":"r","title":"old"}}]'
        [IO.File]::WriteAllText($source, $text)
        [IO.File]::WriteAllText($target, $text)
        [IO.File]::WriteAllText((Join-Path $folder 'go'), '')
        if ($case -ne 'inherited') { Set-TestProtection $target $case }
        $security = Get-TestSecurity $target
        $old = (Get-FileHash -LiteralPath $target).Hash
        Push-Location -LiteralPath $folder
        try {
            & $binary $mode edited *> 'worker.log'
            $code = $LASTEXITCODE
            $same = (Get-TestSecurity $target) -ceq $security
            $intact = (Get-FileHash -LiteralPath $target).Hash -eq $old
            $ok = $same -and !(Get-ChildItem -Force -Filter '.zanmind-*.tmp') -and
                ($target -eq $source -or (Get-FileHash -LiteralPath $source).Hash -eq $old) -and
                !(Select-String -LiteralPath worker.log -Pattern 'guard \(|fatal \(|Unhandled exception')
            if ($case -eq 'denied') {
                $ok = $ok -and $code -eq 3 -and $intact
                if ($ok) {
                    Set-TestProtection $target 'protected'
                    $security = Get-TestSecurity $target
                    & $binary $mode edited *> 'retry.log'
                    $ok = $LASTEXITCODE -eq 0 -and (Get-TestSecurity $target) -ceq $security -and
                        ($target -eq $source -or (Get-FileHash -LiteralPath $source).Hash -eq $old) -and
                        (Test-EditedArchive $target) -and !(Get-ChildItem -Force -Filter '.zanmind-*.tmp') -and
                        !(Select-String -LiteralPath retry.log -Pattern 'guard \(|fatal \(|Unhandled exception')
                }
            } else { $ok = $ok -and $code -eq 0 -and !$intact -and (Test-EditedArchive $target) }
            $result = if ($ok) { 'PASS' } else { $failures++; 'FAIL' }
            Write-Output "$result $mode $case exit=$code same_owner_dacl=$same unchanged=$intact"
        } finally { Pop-Location }
    }
}
if ((Get-FileHash -LiteralPath $binary).Hash -ne $hash -or $failures) { throw "ACL regression failures=$failures" }

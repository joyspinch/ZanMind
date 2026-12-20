# Local and CI release gate. Run in an interactive Windows session with Python 3.11+.
[CmdletBinding()]
param([string]$Signing, [string]$CompilerSha256, [switch]$RequireClean, [string]$UpdatePublicKey)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
. (Join-Path $PSScriptRoot 'release_policy.ps1')
if (!$ZanWindows) { throw 'Windows desktop required' }
if ($env:PYTHONOPTIMIZE) { throw 'Desktop assertions require PYTHONOPTIMIZE to be unset.' }
if ($env:ZAN_RUNTIME_OBJ -or $env:ZAN_RUNTIME_EXTRA_OBJS -or $env:ZAN_RUNTIME_BUNDLE_ROOT) {
    throw 'Release builds require the SDK runtime without external object overrides.'
}
$compiler = Resolve-ZanCompiler
$sdk = Split-Path -Parent (Split-Path -Parent $compiler)
$binary = Join-Path $Root 'build/ZanMind.exe'
function Get-ReleaseInputs {
    $entries = [ordered]@{}
    $paths = @(git -C $Root -c core.quotepath=false ls-files --cached --others --exclude-standard -- src packages scripts tests assets README.md PRIVACY.md VERSION zan.proj qa/ArchiveRoundtrip.zan qa/archive_roundtrip.py qa/preferences_gui.py qa/desktop_archive.py qa/recovery_startup.py qa/windows_desktop.py qa/save_identity.py qa/snapshot_identity.py qa/snapshot_transaction.py)
    if ($LASTEXITCODE -or !$paths) { throw 'Unable to enumerate release sources.' }
    $paths += 'scripts/portable/Update.zan','scripts/portable/trust.ps1','qa/snapshot_creation.py','qa/recovery_rotation.py'
    $paths += 'qa/RouteSvg.zan','qa/route_svg.py','qa/storage_windows.ps1'
    $paths += 'qa/storage_metadata.py','qa/ai_branch_changes.py'
    $paths += 'qa/test_storage_late.ps1','qa/SaveMetadataBarrier.zan','qa/storage_metadata_late.py',
        'qa/CreateStageBarrier.zan','qa/WindowsLinkBarrier.zan','qa/storage_windows_replace.py','qa/storage_late_permissions.py',
        'qa/storage_stage_integrity.py','qa/storage_stage_identity.py','qa/storage_stage_attachments.py',
        'qa/storage_stage_permissions.py','qa/storage_sharing.py','qa/storage_destination_identity.py',
        'qa/storage_interruption.py','qa/verify_delivery.py'
    foreach ($path in ($paths | Sort-Object -Unique)) {
        $full = Join-Path $Root $path
        if ($full -eq $selector.Path -or $full -eq $UpdatePublicKey) { continue }
        $entries[$path] = Get-ReleaseHash $full
    }
    Add-SdkInputs $entries $compiler $Root
    if ($UpdatePublicKey) { $entries['portable/publicKey'] = Get-ReleaseHash $UpdatePublicKey }
    return $entries
}
function Invoke-ReleaseStep([string]$Program, [string[]]$Values) {
    & $Program @Values
    if ($LASTEXITCODE -ne 0) { throw "Release step failed ($LASTEXITCODE): $Program $($Values[0])" }
}
function Assert-ReleaseInputs {
    if ((Get-ReleaseHash $binary) -ne $tested) { throw 'Release inputs changed during acceptance (ZanMind.exe).' }
    $after = Get-ReleaseInputs
    if ((ConvertTo-Json $after -Compress) -cne (ConvertTo-Json $before -Compress)) {
        $changes = @(@($before.Keys) + @($after.Keys) | Sort-Object -Unique |
            Where-Object { $after[$_] -cne $before[$_] })
        throw "Release inputs changed during acceptance ($($changes -join ', '))."
    }
}
$dirty = @(git -C $Root status --porcelain)
if ($LASTEXITCODE -or ($RequireClean -and $dirty.Count)) { throw 'Clean release requires a clean Git checkout.' }
$revision = git -C $Root rev-parse HEAD
if ($LASTEXITCODE) { throw 'No release revision' }
$previousZanc = $env:ZANC
$previousRuntimeCache = $env:ZAN_RUNTIME_CACHE_DIR
$selector = $null
$pushed = $false
try {
    if ($PSBoundParameters.ContainsKey('Signing')) { $selector = Open-WindowsSigning $Signing }
    $signed = [bool]$selector.Thumbprint
    if ($UpdatePublicKey) {
        if ($signed) { throw 'MSI-only signing excludes portable update builds.' }
        $UpdatePublicKey = (Resolve-Path -LiteralPath $UpdatePublicKey).Path
        . (Join-Path $PSScriptRoot 'portable/trust.ps1')
        $null = Read-UpdatePublisher $UpdatePublicKey
    }
    $env:ZANC = $compiler
    # Separate source builds from developer sessions and keep staged SDKs immutable.
    $env:ZAN_RUNTIME_CACHE_DIR = Join-Path $Root ('build/test_artifacts/rt-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $env:ZAN_RUNTIME_CACHE_DIR -Force | Out-Null
    Push-Location -LiteralPath $Root
    $pushed = $true
    $before = Get-ReleaseInputs
    $version = Read-ReleaseVersion (Join-Path $Root 'VERSION') $before['VERSION']
    $sdkVersion = Read-ReleaseVersion (Join-Path $sdk 'VERSION') $before['sdk/VERSION']
    if ($CompilerSha256 -and $CompilerSha256 -ne $before['sdk/compiler']) { throw 'Unexpected Zan compiler hash' }
    $compilerInfo = & $compiler --version
    if ($LASTEXITCODE -or $compilerInfo -isnot [string] -or
        $compilerInfo -cnotmatch '^zanc2? ([0-9]+\.[0-9]+\.[0-9]+)(?: |$)' -or $Matches[1] -cne $sdkVersion) {
        throw "Compiler version does not match SDK $sdkVersion."
    }
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','scripts/test_core.ps1')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','qa/storage_windows.ps1','build/mindmap_tests.exe')
    Invoke-ReleaseStep python @('-I','-B','qa/storage_metadata.py','build/mindmap_tests.exe')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','tests/test_preferences.ps1')
    $staging = Join-Path $Root ('build/test_artifacts/staging-' + [Guid]::NewGuid().ToString('N'))
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','qa/test_storage_late.ps1','-Compiler',$compiler,
        '-Platform','win','-OutputDirectory',$staging)
    Invoke-ReleaseStep python @('-I','-B','qa/storage_stage_integrity.py',(Join-Path $staging 'barrier.exe'))
    Invoke-ReleaseStep python @('-I','-B','qa/storage_stage_identity.py',(Join-Path $staging 'barrier.exe'))
    Invoke-ReleaseStep python @('-I','-B','qa/storage_destination_identity.py',(Join-Path $staging 'barrier.exe'))
    Invoke-ReleaseStep python @('-I','-B','qa/storage_stage_attachments.py',(Join-Path $staging 'barrier.exe'))
    Invoke-ReleaseStep python @('-I','-B','qa/storage_stage_permissions.py',(Join-Path $staging 'barrier.exe'))
    Invoke-ReleaseStep python @('-B','qa/archive_roundtrip.py')
    Invoke-ReleaseStep python @('-I','-B','qa/route_svg.py')
    Invoke-ReleaseStep python @('-B','tests/test_save_conflict.py','build/mindmap_tests.exe')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','scripts/test_core.ps1','-Scale')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','tests/test_portable_update.ps1')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','scripts/build_app.ps1','-Release')
    $tested = Get-ReleaseHash $binary
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/save_identity.py','--language','all')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/save_identity.py','--language','all','--readonly')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/save_identity.py','--language','all','--deny-write')
    foreach ($metadata in 'hardlink','stream') {
        Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/save_identity.py','--language','all','--metadata',$metadata)
    }
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/snapshot_identity.py')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/snapshot_transaction.py')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/snapshot_creation.py')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/recovery_rotation.py','--turns','60')
    Invoke-ReleaseStep python @('-B','qa/recovery_startup.py','--exe',$binary,'--backend','both','--rounds','12')
    Invoke-ReleaseStep python @('-B','tests/test_diagnostics.py')
    Invoke-ReleaseStep pwsh @('-NoProfile','-File','scripts/test_app.ps1')
    Invoke-ReleaseStep python @('-B','qa/preferences_gui.py')
    Invoke-ReleaseStep python @('-B','qa/desktop_archive.py','--gui')
    Invoke-ReleaseStep python @('-I','-B','qa/windows_desktop.py','qa/ai_branch_changes.py','--exe',$binary)
    foreach ($test in 'test_ai','test_layout','test_workflows','test_dialogs','test_recovery') {
        Invoke-ReleaseStep python @('-B',"scripts/$test.py")
    }
    Assert-ReleaseInputs
    $work = Join-Path $Root ('build/test_artifacts/release-' + [Guid]::NewGuid().ToString('N'))
    New-Item -ItemType Directory -Path $work | Out-Null
    $params = @('-NoProfile','-File','scripts/package_installer.ps1','-OutDir',$work)
    if ($signed) { $params += @('-Signing',$selector.Path) }
    Invoke-ReleaseStep pwsh $params
    # Never put an unsigned ZIP next to a requested signed release.
    if (!$signed) {
        $portable = @('-NoProfile','-File','scripts/package_windows.ps1','-OutDir',$work)
        if ($UpdatePublicKey) { $portable += @('-UpdatePublicKey',$UpdatePublicKey) }
        Invoke-ReleaseStep pwsh $portable
    }
    $artifacts = Get-ReleasePackages $work $signed
    if ($signed) {
        $msi = Join-Path $work ($artifacts.Keys -match '\.msi$')[0]
        Assert-SignedInstaller $msi $selector.Thumbprint $binary $before
    } else {
        $zip = Join-Path $work ($artifacts.Keys -match '\.zip$')[0]
        $updater = Test-PortablePackage $zip $tested $before $version
    }
    Assert-ReleaseInputs
    if ((ConvertTo-Json (Get-ReleasePackages $work $signed) -Compress) -cne (ConvertTo-Json $artifacts -Compress)) {
        throw 'Package changed during verification.'
    }
    $report = [ordered]@{version=$version; revision=$revision; dirty=($dirty.Count -gt 0); inputs=$before;
        testedExe=$tested; packages=$artifacts; sdkVersion=$sdkVersion; signed=$signed
        desktopBackendRequested=$(if ($env:ZAN_GUI_BACKEND) { $env:ZAN_GUI_BACKEND } else { 'default' })}
    if ($UpdatePublicKey) { $report.portableUpdater = $updater }
    $report | ConvertTo-Json -Depth 4 | Set-Content -LiteralPath (Join-Path $work 'release.json') -Encoding utf8
    $destination = Join-Path $Root "build/release-$version-$($tested.Substring(0,12))-$([Guid]::NewGuid().ToString('N').Substring(0,6))"
    if (Test-Path -LiteralPath $destination) { throw 'Release directory already exists.' }
    [IO.Directory]::Move($work, $destination)
    Write-Host "[ZanMind] Verified release $destination"
} finally {
    if ($selector) { $selector.Stream.Dispose() }
    if ($pushed) { Pop-Location }
    $env:ZANC = $previousZanc
    $env:ZAN_RUNTIME_CACHE_DIR = $previousRuntimeCache
}

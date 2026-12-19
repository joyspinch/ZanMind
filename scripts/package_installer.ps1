# Package a native build with the same SDK used for compilation.
[CmdletBinding()]
param(
    [ValidateSet('windows','linux','macos')][string]$Target,
    [ValidateSet('x64','arm64')][string]$Arch,
    [string]$Source,
    [string]$Signing,
    [string]$OutDir,
    [string]$SdkRoot
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
. (Join-Path $PSScriptRoot 'release_policy.ps1')
if (!$SdkRoot) { $SdkRoot = Split-Path -Parent (Split-Path -Parent (Resolve-ZanCompiler)) }
$tool = Join-Path $SdkRoot 'scripts/zan_installer.py'
if (!(Test-Path -LiteralPath $tool -PathType Leaf)) { throw 'Use a Zan SDK with scripts/zan_installer.py or specify -SdkRoot.' }
if (!$Target) {
    $Target = if ($ZanWindows) { 'windows' } elseif ($IsMacOS) { 'macos' } else { 'linux' }
}
if (!$Arch) { $Arch = [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture.ToString().ToLowerInvariant() }
if (!$OutDir) { $OutDir = Join-Path $Root 'build' }
if (!$Source) {
    $file = @{ windows='ZanMind.exe'; linux='ZanMind'; macos='ZanMind.app' }[$Target]
    $Source = Join-Path $Root "build/$file"
}
$version = (Get-Content -Raw -LiteralPath (Join-Path $Root 'VERSION')).Trim()
$python = if (Get-Command python3 -CommandType Application -ErrorAction SilentlyContinue) { 'python3' } else { 'python' }
if ($ZanWindows) { $python = 'python' }
$localWix = Join-Path $Root 'build/tools/wix/wix.exe'
$previousWix = $env:ZAN_WIX
$selector = $null
try {
    if ($PSBoundParameters.ContainsKey('Signing')) {
        if ([string]::IsNullOrWhiteSpace($Signing)) { throw 'Expected a signing configuration file.' }
        if ($Target -eq 'windows') {
            $selector = Open-WindowsSigning $Signing
            $Signing = if ($selector.Thumbprint) { $selector.Path }
        }
    }
    if (!$previousWix -and (Test-Path -LiteralPath $localWix -PathType Leaf)) { $env:ZAN_WIX = $localWix }
    $params = @('-I', '-B', $tool, '--id', 'org.zan.zanmind', '--name', 'ZanMind', '--version', $version,
        '--target', $Target, '--arch', $Arch, '--source', $Source, '--out-dir', $OutDir,
        '--extra', (Join-Path $Root 'README.md'), '--extra', (Join-Path $Root 'PRIVACY.md'))
    if ($Target -eq 'linux') {
        $params += @('--desktop-icon', (Join-Path $Root 'assets/ZanMind.ico'))
        $usage = & $python -I -B $tool --help
        if ($LASTEXITCODE -ne 0) { throw 'Cannot check the SDK installer options.' }
        if ($usage -match '--deb-recommends\b') {
            $params += @('--deb-recommends', 'fonts-noto-cjk | fonts-wqy-microhei')
        } else {
            Write-Warning 'This SDK cannot recommend CJK fonts. Check the Linux desktop fonts separately.'
        }
    }
    if ($Signing) { $params += @('--signing', $Signing) }
    & $python @params
    if ($LASTEXITCODE -ne 0) { throw 'Installer verification failed.' }
} finally {
    if ($selector) { $selector.Stream.Dispose() }
    $env:ZAN_WIX = $previousWix
}

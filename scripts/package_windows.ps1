# Package only the tested binary and user documentation. Do not include local app data or fixtures.
param([string]$OutDir, [string]$UpdatePublicKey)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$build = Join-Path $Root 'build'
$binary = Join-Path $build 'ZanMind.exe'
if (-not (Test-Path -LiteralPath $binary -PathType Leaf)) { throw 'Build the Windows release first.' }
$files = @($binary, (Join-Path $Root 'README.md'), (Join-Path $Root 'PRIVACY.md'))
if (!$OutDir) { $OutDir = $build }
New-Item -ItemType Directory -Path $OutDir -Force | Out-Null
$version = (Get-Content -LiteralPath (Join-Path $Root 'VERSION') -Raw).Trim()
if ($version -notmatch '^\d+\.\d+\.\d+$') { throw 'Invalid application version' }
$work = Join-Path $build ('test_artifacts/package-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $work -Force | Out-Null
if ($UpdatePublicKey) {
    . (Join-Path $PSScriptRoot 'toolchain.ps1')
    . (Join-Path $PSScriptRoot 'portable/trust.ps1')
    if (!$ZanWindows -or [Runtime.InteropServices.RuntimeInformation]::ProcessArchitecture -ne 'X64') { throw 'Windows x64 required.' }
    New-PortableUpdater (Resolve-ZanCompiler) $UpdatePublicKey $version $work
    $files += @((Join-Path $work 'portable.version'), (Join-Path $work 'ZanMindUpdate.exe'))
}
$archive = Join-Path $work 'portable.zip'
Compress-Archive -LiteralPath $files -DestinationPath $archive -CompressionLevel Optimal
$unpacked = Join-Path $work 'unpacked'
Expand-Archive -LiteralPath $archive -DestinationPath $unpacked
foreach ($file in $files) {
    $copy = Join-Path $unpacked ([IO.Path]::GetFileName($file))
    if ((Get-FileHash -LiteralPath $copy).Hash -ne (Get-FileHash -LiteralPath $file).Hash) {
        throw "Archive verification failed for $copy"
    }
}
$checksum = (Get-FileHash -LiteralPath $archive -Algorithm SHA256).Hash.ToLowerInvariant()
$name = "ZanMind-$version-windows-portable-" + $checksum.Substring(0, 12) + '.zip'
$output = Join-Path $OutDir $name
Move-Item -LiteralPath $archive -Destination $output -Force
[IO.File]::WriteAllText("$output.sha256", "$checksum  $name`n", [Text.Encoding]::ASCII)
Write-Host "[ZanMind] Verified Windows package $output"
Write-Host "SHA256 $checksum"

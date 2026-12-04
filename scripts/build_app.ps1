# build_app.ps1 - Compile ZanMind commercial GUI desktop application
param(
    [switch]$Release,
    [switch]$DebugBuild
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Zanc = 'D:/project/zan-lang/build/zanc.exe'
if (-not (Test-Path $Zanc)) { throw "zanc not found at $Zanc" }

$coreSources = @(Get-ChildItem -Path (Join-Path $Root 'packages\Zan.MindMap\src') -Filter '*.zan' -Recurse |
                 Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$guiPkgSources = @(Get-ChildItem -Path (Join-Path $Root 'packages\Zan.Gui.MindMap\src') -Filter '*.zan' -Recurse |
                   Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$appSources = @(Get-ChildItem -Path (Join-Path $Root 'src') -Filter '*.zan' -Recurse |
                Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })

$allSources = @()
$allSources += $coreSources
$allSources += $guiPkgSources
$allSources += $appSources

$outExe = (Join-Path $Root 'build\ZanMind.exe') -replace '\\', '/'
$htmlEmbed = ((Join-Path $Root 'src\ZanMindApp.html') -replace '\\', '/') + '=ZanMindApp.html'

$flags = @('--auto-stdlib', '--embed', $htmlEmbed, '-o', $outExe)
if ($Release) {
    $flags = @('--auto-stdlib', '--publish', '--subsystem', 'windows', '--embed', $htmlEmbed, '-o', $outExe)
} elseif ($DebugBuild) {
    $flags = @('--auto-stdlib', '-g', '--embed', $htmlEmbed, '-o', $outExe)
}

Write-Host "[ZanMind] Compiling $($allSources.Count) sources -> $outExe"
& $Zanc @allSources @flags
exit $LASTEXITCODE

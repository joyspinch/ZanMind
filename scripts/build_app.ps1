# build_app.ps1 - Compile ZanMind commercial GUI desktop application
param(
    [switch]$Release,
    [switch]$DebugBuild
)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
$Zanc = Resolve-ZanCompiler

$coreSources = @(Get-ChildItem -Path (Join-Path $Root 'packages/Zan.MindMap/src') -Filter '*.zan' -Recurse |
                 Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$guiPkgSources = @(Get-ChildItem -Path (Join-Path $Root 'packages/Zan.Gui.MindMap/src') -Filter '*.zan' -Recurse |
                   Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$appSources = @(Get-ChildItem -Path (Join-Path $Root 'src') -Filter '*.zan' -Recurse |
                Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })

$allSources = @()
$allSources += $coreSources
$allSources += $guiPkgSources
$allSources += $appSources

$buildDir = Join-Path $Root 'build'
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null
$outExe = (Join-Path $buildDir "ZanMind$ZanExeSuffix") -replace '\\', '/'
$htmlEmbed = ((Join-Path $Root 'src/ZanMindApp.html') -replace '\\', '/') + '=ZanMindApp.html'

$compilerDir = Split-Path -Parent $Zanc
$iconsRelativePath = 'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'
$iconsFile = @($compilerDir, (Split-Path -Parent $compilerDir)) |
    ForEach-Object { Join-Path $_ $iconsRelativePath } |
    Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
    Select-Object -First 1
if (-not $iconsFile) {
    throw "Zan.Gui icon resources were not found beside the SDK. Set ZANC to the compiler in a complete Zan SDK."
}
$iconsEmbed = ($iconsFile -replace '\\', '/') + '=icons/tabler.json'

$flags = @('--auto-stdlib', '--embed', $htmlEmbed, '--embed', $iconsEmbed, '-o', $outExe)
if ($ZanWindows) { $flags += @('--icon', (Join-Path $Root 'assets/ZanMind.ico')) }
if ($Release) {
    $flags += @('--publish', '--strip')
    if ($ZanWindows) { $flags += @('--subsystem', 'windows') }
} elseif ($DebugBuild) {
    $flags += '-g'
}

Write-Host "[ZanMind] Compiling $($allSources.Count) sources -> $outExe"
& $Zanc @allSources @flags
exit $LASTEXITCODE

# test_core.ps1 - Compile and execute Zan.MindMap core package tests with leak checks
param([switch]$Scale)
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
$Zanc = Resolve-ZanCompiler

$pkgSources = @(Get-ChildItem -Path (Join-Path $Root 'packages/Zan.MindMap/src') -Filter '*.zan' -Recurse |
                Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$suite = if ($Scale) { 'MindMapScale' } else { 'MindMapTests' }
$testSrc = (Join-Path $Root "packages/Zan.MindMap/tests/$suite.zan") -replace '\\', '/'
$buildDir = Join-Path $Root 'build'
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null
$name = if ($Scale) { 'mindmap_scale' } else { 'mindmap_tests' }
$outExe = (Join-Path $buildDir "$name$ZanExeSuffix") -replace '\\', '/'

Write-Host "[ZanMind] Compiling $($pkgSources.Count) core sources + $suite (--checked)..."
$mode = if ($Scale) { '-O2' } else { '-g' }
& $Zanc @pkgSources $testSrc --auto-stdlib $mode --checked --strict-runtime -o $outExe
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[ZanMind] Running $outExe ..."
Push-Location -LiteralPath $Root
try { & $outExe; $testExitCode = $LASTEXITCODE }
finally { Pop-Location }
exit $testExitCode

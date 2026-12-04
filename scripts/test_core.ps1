# test_core.ps1 - Compile and execute Zan.MindMap core package tests with leak checks
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
$Zanc = 'D:/project/zan-lang/build/zanc.exe'
if (-not (Test-Path $Zanc)) { throw "zanc not found at $Zanc" }

$pkgSources = @(Get-ChildItem -Path (Join-Path $Root 'packages\Zan.MindMap\src') -Filter '*.zan' -Recurse |
                Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$testSrc = (Join-Path $Root 'packages\Zan.MindMap\tests\MindMapTests.zan') -replace '\\', '/'
$outExe = (Join-Path $Root 'build\mindmap_tests.exe') -replace '\\', '/'

Write-Host "[ZanMind] Compiling $($pkgSources.Count) core sources + test suite..."
& $Zanc @pkgSources $testSrc --auto-stdlib -g -o $outExe
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[ZanMind] Running $outExe ..."
& $outExe
exit $LASTEXITCODE

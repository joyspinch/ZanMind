# test_core.ps1 - Compile and execute Zan.MindMap core package tests with leak checks
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
$Zanc = Resolve-ZanCompiler

$pkgSources = @(Get-ChildItem -Path (Join-Path $Root 'packages/Zan.MindMap/src') -Filter '*.zan' -Recurse |
                Sort-Object FullName | ForEach-Object { $_.FullName -replace '\\', '/' })
$testSrc = (Join-Path $Root 'packages/Zan.MindMap/tests/MindMapTests.zan') -replace '\\', '/'
$buildDir = Join-Path $Root 'build'
New-Item -ItemType Directory -Path $buildDir -Force | Out-Null
$outExe = (Join-Path $buildDir "mindmap_tests$ZanExeSuffix") -replace '\\', '/'

Write-Host "[ZanMind] Compiling $($pkgSources.Count) core sources + test suite..."
& $Zanc @pkgSources $testSrc --auto-stdlib -g -o $outExe
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "[ZanMind] Running $outExe ..."
Push-Location -LiteralPath $Root
try { & $outExe; $testExitCode = $LASTEXITCODE }
finally { Pop-Location }
exit $testExitCode

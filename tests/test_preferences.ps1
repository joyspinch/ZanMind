$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $Root 'scripts/toolchain.ps1')
$compiler = Resolve-ZanCompiler
$dir = Join-Path $Root 'build/test_artifacts/preferences'
New-Item -ItemType Directory -Path $dir -Force | Out-Null
$exe = Join-Path $dir "PreferencesTests$ZanExeSuffix"
& $compiler (Join-Path $Root 'packages/Zan.MindMap/src/MindMap/Codec/MindFile.zan') (Join-Path $Root 'src/ZanMindPrefs.zan') (Join-Path $Root 'tests/PreferencesTests.zan') --auto-stdlib --checked --strict-runtime -o $exe
if ($LASTEXITCODE) { exit $LASTEXITCODE }
& $exe $dir
exit $LASTEXITCODE

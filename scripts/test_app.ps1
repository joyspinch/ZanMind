# Run the built desktop application in an isolated profile on a desktop session.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $PSScriptRoot 'toolchain.ps1')
$exe = Join-Path $Root "build/ZanMind$ZanExeSuffix"
if (-not (Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Run scripts/build_app.ps1 first.' }
$runDir = Join-Path $Root ('build/test_artifacts/ui-' + [Guid]::NewGuid().ToString('N'))
New-Item -ItemType Directory -Path $runDir -Force | Out-Null
$steps = Join-Path $runDir 'zoom.txt'
$commands = @(
    'redraw full', 'clickid BtnZoomReset', 'redraw full', 'dump tree reset.json',
    'clickid BtnZoomIn', 'redraw full', 'dump tree in.json',
    'clickid BtnZoomOut', 'redraw full', 'dump tree out.json', 'quit'
)
[IO.File]::WriteAllLines($steps, [string[]]$commands)

$start = [Diagnostics.ProcessStartInfo]::new()
$start.FileName = $exe
$start.WorkingDirectory = $Root
$start.UseShellExecute = $false
$start.WindowStyle = [Diagnostics.ProcessWindowStyle]::Hidden
$start.RedirectStandardError = $true
foreach ($name in 'LOCALAPPDATA', 'HOME', 'XDG_CONFIG_HOME', 'XDG_STATE_HOME', 'ZAN_UI_OUT') {
    $start.EnvironmentVariables[$name] = $runDir
}
$start.EnvironmentVariables['ZAN_UI_SCRIPT'] = $steps
Write-Host "[ZanMind] Desktop smoke test -> $runDir"
$app = [Diagnostics.Process]::Start($start)
try {
    $stderr = $app.StandardError.ReadToEndAsync()
    if (-not $app.WaitForExit(30000)) {
        $app.Kill()
        throw 'ZanMind did not finish the UI script within 30 seconds.'
    }
    $diagnostics = $stderr.GetAwaiter().GetResult()
    if ($app.ExitCode -ne 0 -or $diagnostics -match 'guard \(|Unhandled exception') {
        throw "ZanMind failed (exit $($app.ExitCode)) $diagnostics"
    }
} finally { $app.Dispose() }

$log = Get-Content -LiteralPath (Join-Path $runDir 'results.log') -Raw -Encoding UTF8
if ($log -notmatch 'DONE pass=\d+ fail=0 command_errors=0\b') { throw $log }
function Find-ZanMindControl($Node, $Name) {
    if ($Node.name -eq $Name) { return $Node }
    foreach ($child in $Node.kids) {
        $hit = Find-ZanMindControl $child $Name
        if ($hit) { return $hit }
    }
}
foreach ($step in 'reset', 'in', 'out') {
    $tree = Get-Content -LiteralPath (Join-Path $runDir "$step.json") -Raw -Encoding UTF8 | ConvertFrom-Json
    $canvas = Find-ZanMindControl $tree.root 'mindcanvas'
    $zoom = Find-ZanMindControl $tree.root 'BtnZoomReset'
    if ($canvas.kind -ne 'MindCanvas' -or !$canvas.visible -or $canvas.w -le 0 -or $canvas.h -le 0) {
        throw "No visible canvas after $step"
    }
    $expected = if ($step -eq 'in') { '120%' } else { '100%' }
    if ($zoom.text -ne $expected) { throw "Expected $expected after $step, got '$($zoom.text)'" }
}
Write-Host '[ZanMind] PASS - visible canvas and zoom 100% -> 120% -> 100%'

$ZanWindows = [IO.Path]::DirectorySeparatorChar -eq '\'
$ZanExeSuffix = if ($ZanWindows) { '.exe' } else { '' }

function Resolve-ZanCompiler {
    $name = 'zanc' + $ZanExeSuffix
    $name2 = 'zanc2' + $ZanExeSuffix
    if ($env:ZANC) {
        $compiler = Get-Command -Name $env:ZANC -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
        if ($compiler) { return $compiler.Source }
        throw 'ZANC must name an executable Zan compiler.'
    }
    $compiler = Get-Command -Name $name -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($compiler) { return $compiler.Source }
    $sibling = Join-Path (Split-Path -Parent $Root) "zan-lang/build/$name"
    if (Test-Path -LiteralPath $sibling -PathType Leaf) { return $sibling }
    $sibling2 = Join-Path (Split-Path -Parent $Root) "zan-lang/build/$name2"
    if (Test-Path -LiteralPath $sibling2 -PathType Leaf) { return $sibling2 }
    throw 'Zan compiler not found. Set ZANC or add zanc to PATH.'
}

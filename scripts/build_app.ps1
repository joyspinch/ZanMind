# build_app.ps1 - Compile ZanMind commercial GUI desktop application
param(
    [switch]$Release,
    [switch]$DebugBuild,
    [switch]$MacAppBundle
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
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

if ($MacAppBundle -or ($IsMacOS -and $Release)) {
    $version = (Get-Content -Raw -LiteralPath (Join-Path $Root 'VERSION')).Trim()
    $appBundle = Join-Path $buildDir 'ZanMind.app'
    $contentsDir = Join-Path $appBundle 'Contents'
    $macosDir = Join-Path $contentsDir 'MacOS'
    $resourcesDir = Join-Path $contentsDir 'Resources'
    New-Item -ItemType Directory -Path $macosDir -Force | Out-Null
    New-Item -ItemType Directory -Path $resourcesDir -Force | Out-Null

    $bundleExe = Join-Path $macosDir 'ZanMind'
    Copy-Item -LiteralPath $outExe -Destination $bundleExe -Force
    if (-not $ZanWindows -and (Get-Command chmod -CommandType Application -ErrorAction SilentlyContinue)) {
        & chmod +x $bundleExe
    }

    $plist = @"
<?xml version="1.0" encoding="UTF-8"?>
<!DOCTYPE plist PUBLIC "-//Apple//DTD PLIST 1.0//EN" "http://www.apple.com/DTDs/PropertyList-1.0.dtd">
<plist version="1.0">
<dict>
    <key>CFBundleDevelopmentRegion</key>
    <string>en</string>
    <key>CFBundleDisplayName</key>
    <string>ZanMind</string>
    <key>CFBundleExecutable</key>
    <string>ZanMind</string>
    <key>CFBundleIdentifier</key>
    <string>org.zan.zanmind</string>
    <key>CFBundleInfoDictionaryVersion</key>
    <string>6.0</string>
    <key>CFBundleName</key>
    <string>ZanMind</string>
    <key>CFBundlePackageType</key>
    <string>APPL</string>
    <key>CFBundleShortVersionString</key>
    <string>$version</string>
    <key>CFBundleVersion</key>
    <string>$version</string>
    <key>NSHighResolutionCapable</key>
    <true/>
    <key>CFBundleDocumentTypes</key>
    <array>
        <dict>
            <key>CFBundleTypeExtensions</key>
            <array>
                <string>xmind</string>
                <string>xmin</string>
            </array>
            <key>CFBundleTypeName</key>
            <string>XMind Workbook</string>
            <key>CFBundleTypeRole</key>
            <string>Editor</string>
        </dict>
    </array>
</dict>
</plist>
"@
    $plistPath = Join-Path $contentsDir 'Info.plist'
    [IO.File]::WriteAllText($plistPath, $plist, (New-Object System.Text.UTF8Encoding($false)))
    Write-Host "[ZanMind] Assembled macOS app bundle -> $appBundle"
}
exit 0

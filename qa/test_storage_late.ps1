param(
    [Parameter(Mandatory)][string]$Compiler,
    [Parameter(Mandatory)][ValidateSet('win', 'linux')][string]$Platform,
    [Parameter(Mandatory)][string]$OutputDirectory
)

$ErrorActionPreference = 'Stop'
$PSNativeCommandUseErrorActionPreference = $true
$compilerPath = (Resolve-Path -LiteralPath $Compiler).Path
$output = New-Item -ItemType Directory -Path $OutputDirectory
$oldCache = $env:ZAN_RUNTIME_CACHE_DIR
Push-Location (Split-Path -Parent $PSScriptRoot)
try {
    $env:ZAN_RUNTIME_CACHE_DIR = (New-Item -ItemType Directory -Path "$output/cache").FullName
    $sources = @(Get-ChildItem packages/Zan.MindMap/src -Recurse -Filter '*.zan' |
        Sort-Object FullName | ForEach-Object { $_.FullName.Replace('\', '/') })
    $target = @()
    if ($Platform -eq 'linux') {
        $target = @('--target', 'linux-x64-musl')
        $anonymous = "$output/anonymous.exe"
        & $compilerPath @sources qa/SaveMetadataBarrier.zan --auto-stdlib --checked --strict-runtime -O2 @target -o $anonymous
        $linuxAnonymous = wsl -d Ubuntu --exec wslpath -u ($anonymous.Replace('\', '/'))
        wsl -d Ubuntu --exec python3 -I -B qa/storage_anonymous_replace.py $linuxAnonymous > "$output/anonymous.json"
        $proof = Get-Content -LiteralPath "$output/anonymous.json" -Raw | ConvertFrom-Json
        if (!$proof.passed -or $proof.sha256 -ne (Get-FileHash -LiteralPath $anonymous).Hash -or
            $proof.cases.Count -ne 20 -or $proof.counts.kill -ne 8) { throw 'Unexpected replacement report' }
        Write-Output "PASS Linux anonymous replacement $($proof.sha256)"
    } else {
        $protected = "$output/protected.exe"
        $create = "$output/create.exe"
        $link = "$output/link.exe"
        & $compilerPath @sources qa/SaveMetadataBarrier.zan --auto-stdlib --checked --strict-runtime -O2 -o $protected
        & $compilerPath @sources qa/CreateStageBarrier.zan --auto-stdlib --checked --strict-runtime -O2 -o $create
        & $compilerPath qa/WindowsLinkBarrier.zan --auto-stdlib --checked --strict-runtime -O2 -o $link
        python -I -B qa/storage_windows_replace.py $protected $create $link > "$output/protected.json"
        $proof = Get-Content -LiteralPath "$output/protected.json" -Raw | ConvertFrom-Json
        if (!$proof.passed -or $proof.cases.Count -ne 36 -or
            $proof.binaries.replace -ne (Get-FileHash -LiteralPath $protected).Hash -or
            $proof.binaries.create -ne (Get-FileHash -LiteralPath $create).Hash -or
            $proof.binaries.link -ne (Get-FileHash -LiteralPath $link).Hash) { throw 'Unexpected NTFS report' }
        Write-Output "PASS Windows protected staging $($proof.binaries.replace)"
    }
    $target += @('--define', 'QA_NAMED_STAGE')
    $exe = "$output/barrier.exe"
    & $compilerPath @sources qa/SaveMetadataBarrier.zan --auto-stdlib --checked --strict-runtime -O2 @target -o $exe
    if ($Platform -eq 'win') {
        python -I -B qa/storage_metadata_late.py $exe > "$output/report.json"
    } else {
        $linuxExe = wsl -d Ubuntu --exec wslpath -u ($exe.Replace('\', '/'))
        wsl -d Ubuntu --exec python3 -I -B qa/storage_metadata_late.py $linuxExe > "$output/report.json"
    }
    $report = Get-Content -LiteralPath "$output/report.json" -Raw | ConvertFrom-Json
    if ($report.sha256 -ne (Get-FileHash -LiteralPath $exe).Hash -or $report.cases.Count -ne 4) {
        throw 'Unexpected barrier report'
    }
    Write-Output "PASS $Platform $($report.sha256)"
} finally {
    $env:ZAN_RUNTIME_CACHE_DIR = $oldCache
    Pop-Location
}

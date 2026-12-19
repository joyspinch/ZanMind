# Windows integration test. Only an ephemeral in-memory signing key is used.
$ErrorActionPreference = 'Stop'
$Root = Split-Path -Parent $PSScriptRoot
. (Join-Path $Root 'scripts/toolchain.ps1')
. (Join-Path $Root 'scripts/portable/trust.ps1')
$publish = Join-Path $Root 'scripts/portable/publish.ps1'
$work = Join-Path $Root ('build/test_artifacts/更新 test-' + [Guid]::NewGuid().ToString('N'))
$app = Join-Path $work 'installed'
$package = Join-Path $work 'release'
$feed = Join-Path $work 'offline'
New-Item -ItemType Directory -Path $app,$package | Out-Null
$key = Join-Path $work 'public.pem'
$signature = Join-Path $work 'signature.bin'
$tool = Join-Path $app 'ZanMindUpdate.exe'
$rsa = [Security.Cryptography.RSA]::Create(2048)
function Get-TestHash([string]$File) { (Get-FileHash -LiteralPath $File).Hash.ToLowerInvariant() }
function Invoke-UpdateTest([int]$Expected) {
    & $tool --apply $feed
    if ($LASTEXITCODE -ne $Expected) { throw "Expected $Expected, got $LASTEXITCODE" }
}
function Assert-Original([string]$Location) {
    foreach ($name in $old.Keys) {
        if ([IO.File]::ReadAllText((Join-Path $Location $name)) -cne $old[$name]) { throw "Old $name was lost." }
    }
}
try {
    [IO.File]::WriteAllText($key, $rsa.ExportSubjectPublicKeyInfoPem())
    New-PortableUpdater (Resolve-ZanCompiler) $key '0.1.0' $app
    $old = [ordered]@{'ZanMind.exe'='old'; 'README.md'='old docs'; 'PRIVACY.md'='old privacy'; 'portable.version'='0.1.0'}
    $sources = @()
    $hashes = @{}
    foreach ($name in $old.Keys) {
        $path = Join-Path $work $name
        $sources += $path
        $value = if ($name -eq 'portable.version') { '0.2.0' } else { 'next ' + $name }
        [IO.File]::WriteAllText($path, $value)
        $hashes[$name] = Get-TestHash $path
        [IO.File]::WriteAllText((Join-Path $app $name), $old[$name])
    }
    $zip = Join-Path $package 'test.zip'
    Compress-Archive -LiteralPath $sources -DestinationPath $zip
    $report = @{version='0.2.0'; packages=@{'test.zip'=Get-TestHash $zip}; testedExe=$hashes['ZanMind.exe']; inputs=$hashes}
    $report | ConvertTo-Json | Set-Content -LiteralPath (Join-Path $package 'release.json')
    & $publish -Directory $feed -Release $package
    $request = [IO.File]::ReadAllBytes((Join-Path $feed 'signing-request.json'))
    $sig = $rsa.SignData($request, 'SHA256', [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    [IO.File]::WriteAllBytes($signature, $sig)
    & $publish -Directory $feed -Signature $signature -PublicKey $key
    $manifest = Join-Path $feed 'manifest.json'
    $original = [IO.File]::ReadAllText($manifest)
    [IO.File]::WriteAllText($manifest, $original.Replace('0.2.0','0.9.0'))
    Invoke-UpdateTest 4
    foreach ($change in @(@('windows-x64','other-host'), @('README.md','secret.md'), @('0.2.0','0.2.1'))) {
        $other = [Text.Encoding]::UTF8.GetString($request).Replace($change[0], $change[1])
        $sig = $rsa.SignData([Text.Encoding]::UTF8.GetBytes($other), 'SHA256', [Security.Cryptography.RSASignaturePadding]::Pkcs1)
        [IO.File]::WriteAllText($manifest, $other.Replace('"signature":""', '"signature":"' + [Convert]::ToHexString($sig).ToLowerInvariant() + '"'))
        Invoke-UpdateTest 4
    }
    [IO.File]::WriteAllText($manifest, $original)
    $archive = Join-Path $feed 'release.zip'
    $bytes = [IO.File]::ReadAllBytes($archive)
    $bytes[12] = $bytes[12] -bxor 1
    [IO.File]::WriteAllBytes($archive, $bytes)
    Invoke-UpdateTest 7
    $bytes[12] = $bytes[12] -bxor 1
    [IO.File]::WriteAllBytes($archive, $bytes)
    $marker = Join-Path $app 'portable.version'
    [IO.File]::WriteAllText($marker, '0.3.0')
    Invoke-UpdateTest 6
    [IO.File]::WriteAllText($marker, '0.1.0')
    Assert-Original $app
    # A locked third file allows staging but prevents publication after two replacements.
    $lock = [IO.File]::Open((Join-Path $app 'PRIVACY.md'), 'Open', 'Read', 'ReadWrite')
    try { Invoke-UpdateTest 7 } finally { $lock.Dispose() }
    Assert-Original $app
    if (Test-Path -LiteralPath (Join-Path $app '_appupdate/phase')) { throw 'Rollback did not finish.' }
    Invoke-UpdateTest 0
    Assert-Original (Join-Path $app '_backup')
    foreach ($name in $old.Keys) {
        if ((Get-TestHash (Join-Path $app $name)) -cne $hashes[$name]) { throw "Unexpected installed $name" }
    }
    Invoke-UpdateTest 6
    Assert-Original (Join-Path $app '_backup')
    $fixture = Join-Path $work 'PortableInterrupted.exe'
    & (Resolve-ZanCompiler) (Join-Path $PSScriptRoot 'PortableInterrupted.zan') --auto-stdlib --checked -o $fixture
    if ($LASTEXITCODE) { throw 'Unable to build the interrupted update fixture.' }
    foreach ($phase in 'publishing','committed') {
        foreach ($name in $old.Keys) { [IO.File]::WriteAllText((Join-Path $app $name), $old[$name]) }
        & $fixture $phase
        if ($LASTEXITCODE) { throw "Could not create $phase state ($LASTEXITCODE)." }
        Assert-Original (Join-Path $app '_backup')
        if ([IO.File]::ReadAllText($marker) -cne '0.2.0') { throw 'Expected an already published version.' }
        $bytes[12] = $bytes[12] -bxor 1
        [IO.File]::WriteAllBytes($archive, $bytes)
        Invoke-UpdateTest 7
        if (!(Test-Path -LiteralPath (Join-Path $app '_appupdate/phase'))) { throw 'Invalid ZIP consumed pending state.' }
        $bytes[12] = $bytes[12] -bxor 1
        [IO.File]::WriteAllBytes($archive, $bytes)
        Invoke-UpdateTest 0
        if (Test-Path -LiteralPath (Join-Path $app '_appupdate')) { throw 'Recovery left pending state.' }
        Assert-Original (Join-Path $app '_backup')
        Invoke-UpdateTest 6
        Write-Host "PASS preserved original backup after interrupted $phase"
    }
    Write-Host 'PASS portable update authentication, product, inventory, downgrade, rollback, retry, backup and replay'
} finally { $rsa.Dispose() }
exit 0

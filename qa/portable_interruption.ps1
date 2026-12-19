# Local-only update rehearsal using two real application binaries and a test version.
param(
    [Parameter(Mandatory)][string]$PreviousRelease,
    [Parameter(Mandatory)][string]$CandidateSha256,
    [string]$TestVersion = '0.1.1'
)
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent $PSScriptRoot
. (Join-Path $root 'scripts/toolchain.ps1')
. (Join-Path $root 'scripts/portable/trust.ps1')
if (!$ZanWindows) { throw 'Requires Windows.' }
$previous = Get-Content -LiteralPath (Join-Path $PreviousRelease 'release.json') -Raw | ConvertFrom-Json -AsHashtable
$candidate = Join-Path $root 'build/ZanMind.exe'
function Get-LocalDigest([string]$Path) {
    (Get-FileHash -LiteralPath $Path).Hash.ToLowerInvariant()
}
if ((Get-LocalDigest $candidate) -ne $CandidateSha256 -or $previous.testedExe -eq $CandidateSha256) {
    throw 'Expected a distinct, pinned new candidate.'
}
$zips = @(Get-ChildItem -LiteralPath $PreviousRelease -Filter '*.zip' -File)
if ($zips.Count -ne 1 -or (Get-LocalDigest $zips[0].FullName) -ne $previous.packages[$zips[0].Name]) {
    throw 'Original ZIP does not match the previous release.'
}
$work = Join-Path $root ('build/test_artifacts/portable-stop-' + [Guid]::NewGuid().ToString('N'))
Write-Output $work
$env:ZAN_RUNTIME_CACHE_DIR = Join-Path $work 'runtime-cache'
$app = Join-Path $work 'installed'
$package = Join-Path $work 'synthetic-release'
$source = Join-Path $work 'next'
$feed = Join-Path $work 'offline'
$publicKey = Join-Path $work 'public.pem'
$signature = Join-Path $work 'signature.bin'
$compiler = Resolve-ZanCompiler
if ((Get-LocalDigest $compiler) -ne $previous.inputs['sdk/compiler']) { throw 'Different compiler.' }
New-Item -ItemType Directory -Path $app,$source,$package,$env:ZAN_RUNTIME_CACHE_DIR | Out-Null
$names = @('ZanMind.exe','README.md','PRIVACY.md')
$zip = [IO.Compression.ZipFile]::OpenRead($zips[0].FullName)
try {
    foreach ($name in $names) {
        $dest = Join-Path $app $name
        [IO.Compression.ZipFileExtensions]::ExtractToFile($zip.GetEntry($name),$dest)
        $expected = if ($name -eq 'ZanMind.exe') { $previous.testedExe } else { $previous.inputs[$name] }
        if ((Get-LocalDigest $dest) -ne $expected) { throw "Unexpected old $name" }
    }
} finally { $zip.Dispose() }
$rsa = [Security.Cryptography.RSA]::Create(2048)
try {
    [IO.File]::WriteAllText($publicKey, $rsa.ExportSubjectPublicKeyInfoPem())
    New-PortableUpdater $compiler $publicKey $previous.version $app
    Copy-Item -LiteralPath $candidate -Destination $source
    Copy-Item -LiteralPath (Join-Path $root 'README.md'),(Join-Path $root 'PRIVACY.md') -Destination $source
    [IO.File]::WriteAllText((Join-Path $source 'portable.version'),$TestVersion)
    $payload = Join-Path $package 'fixture.zip'
    [IO.Compression.ZipFile]::CreateFromDirectory($source,$payload)
    $inputs = @{}
    foreach ($name in $names) { $inputs[$name] = Get-LocalDigest (Join-Path $source $name) }
    if ($inputs['ZanMind.exe'] -ne $CandidateSha256) { throw 'Candidate changed during staging.' }
    @{version=$TestVersion;packages=@{'fixture.zip'=Get-LocalDigest $payload};inputs=$inputs
      testedExe=$inputs['ZanMind.exe'];fixture=$true} | ConvertTo-Json | Set-Content (Join-Path $package 'release.json')
    $prepare = Join-Path $root 'scripts/portable/publish.ps1'
    & $prepare -Release $package -Directory $feed
    $request = [IO.File]::ReadAllBytes((Join-Path $feed 'signing-request.json'))
    $signed = $rsa.SignData($request, 'SHA256', [Security.Cryptography.RSASignaturePadding]::Pkcs1)
    [IO.File]::WriteAllBytes($signature,$signed)
    & $prepare -Directory $feed -Signature $signature -PublicKey $publicKey
} finally { $rsa.Dispose() }
& python -I -B (Join-Path $PSScriptRoot 'portable_interruption.py') $work
exit $LASTEXITCODE

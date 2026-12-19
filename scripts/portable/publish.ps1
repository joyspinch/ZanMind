# Prepare a signing request from a verified portable release, then attach an
# externally generated binary PKCS#1 v1.5/SHA-256 signature. No private key input.
[CmdletBinding(DefaultParameterSetName='Prepare')]
param(
    [Parameter(Mandatory)][string]$Directory,
    [Parameter(Mandatory,ParameterSetName='Prepare')][string]$Release,
    [Parameter(Mandatory,ParameterSetName='Attach')][string]$Signature,
    [Parameter(Mandatory,ParameterSetName='Attach')][string]$PublicKey
)
$ErrorActionPreference = 'Stop'
. (Join-Path $PSScriptRoot 'trust.ps1')
$Directory = [IO.Path]::GetFullPath($Directory)
$zip = Join-Path $Directory 'release.zip'
$request = Join-Path $Directory 'signing-request.json'
$manifest = Join-Path $Directory 'manifest.json'
function Get-BytesHash([byte[]]$Bytes) {
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($Bytes)).ToLowerInvariant()
}
if ($PSCmdlet.ParameterSetName -eq 'Attach') {
    $payload = [IO.File]::ReadAllBytes($request)
    $sig = [IO.File]::ReadAllBytes((Resolve-Path -LiteralPath $Signature).Path)
    $rsa = [Security.Cryptography.RSA]::Create()
    try {
        $rsa.ImportParameters((Read-UpdatePublisher $PublicKey))
        if (!$rsa.VerifyData($payload, $sig, 'SHA256', [Security.Cryptography.RSASignaturePadding]::Pkcs1)) {
            throw 'Detached signature verification failed.'
        }
    } finally { $rsa.Dispose() }
    $text = [Text.Encoding]::UTF8.GetString($payload)
    $info = $text | ConvertFrom-Json
    if (!$text.EndsWith(',"signature":""}') -or $info.packageSha256 -cne (Get-FileHash -LiteralPath $zip).Hash.ToLowerInvariant()) {
        throw 'Invalid request or modified ZIP.'
    }
    $signed = $text.Substring(0, $text.Length - 2) + [Convert]::ToHexString($sig).ToLowerInvariant() + '"}'
    $file = [IO.File]::Open($manifest, 'CreateNew', 'Write', 'None')
    try { $file.Write([Text.Encoding]::UTF8.GetBytes($signed)) } finally { $file.Dispose() }
    Write-Host "Verified update manifest in $Directory"
    return
}

$report = Get-Content -LiteralPath (Join-Path $Release 'release.json') -Raw | ConvertFrom-Json -AsHashtable
$version = $report.version
if ($version -cnotmatch '\A(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}\z') { throw 'Invalid version.' }
$packages = @(Get-ChildItem -LiteralPath $Release -File -Filter '*.zip')
if ($packages.Count -ne 1 -or $report.packages[$packages[0].Name] -cne (Get-FileHash -LiteralPath $packages[0].FullName).Hash.ToLowerInvariant()) {
    throw 'Expected a single portable ZIP matching release.json.'
}
if (Test-Path -LiteralPath $Directory) { throw 'Use a new output directory.' }
New-Item -ItemType Directory -Path $Directory -ErrorAction Stop | Out-Null
$expected = [ordered]@{
    'ZanMind.exe' = $report.testedExe
    'README.md' = $report.inputs['README.md']
    'PRIVACY.md' = $report.inputs['PRIVACY.md']
    'portable.version' = Get-BytesHash ([Text.Encoding]::ASCII.GetBytes($version))
}
$files = @()
$source = [IO.Compression.ZipFile]::OpenRead($packages[0].FullName)
try {
    $output = [IO.Compression.ZipFile]::Open($zip, 'Create')
    try {
        foreach ($name in $expected.Keys) {
            $entry = $source.GetEntry($name)
            if (!$entry -or $entry.Length -gt 64MB) { throw "Missing or oversized portable file $name" }
            $reader = $entry.Open()
            try {
                $bytes = [byte[]]::new($entry.Length)
                $reader.ReadExactly($bytes, 0, $bytes.Length)
                if ($reader.ReadByte() -ne -1) { throw 'ZIP size mismatch.' }
            } finally { $reader.Dispose() }
            $sha = Get-BytesHash $bytes
            if ($sha -cne $expected[$name]) { throw "Unexpected release content for $name" }
            $writer = $output.CreateEntry($name).Open()
            try { $writer.Write($bytes) } finally { $writer.Dispose() }
            $files += [ordered]@{path=$name; size=$bytes.Length; md5=''; sha256=$sha; required=$true}
        }
    } finally { $output.Dispose() }
} finally { $source.Dispose() }
$body = [ordered]@{
    appName='org.zan.zanmind.windows-x64.portable.stable'; version=$version
    releaseDate=''; packageUrl=''; packageSize=(Get-Item -LiteralPath $zip).Length
    packageMd5=''; packageSha256=(Get-FileHash -LiteralPath $zip).Hash.ToLowerInvariant()
    changelog=''; files=$files; signature=''
}
[IO.File]::WriteAllText($request, ($body | ConvertTo-Json -Compress -Depth 5))
Write-Host "Review and sign the exact bytes of $request"

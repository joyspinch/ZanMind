function Read-UpdatePublisher([string]$Path) {
    $pem = Get-Content -LiteralPath $Path -Raw
    if ($pem -cnotmatch '\A\s*-----BEGIN PUBLIC KEY-----[A-Za-z0-9+/=\s]+-----END PUBLIC KEY-----\s*\z') {
        throw 'Expected a single public RSA key in SubjectPublicKeyInfo PEM format.'
    }
    $rsa = [Security.Cryptography.RSA]::Create()
    try {
        $rsa.ImportFromPem($pem)
        $key = $rsa.ExportParameters($false)
        if ($rsa.KeySize -notin 2048,3072,4096 -or [Convert]::ToHexString($key.Exponent) -ne '010001') {
            throw 'Unsupported RSA publisher key.'
        }
        return $key
    } finally { $rsa.Dispose() }
}

function New-PortableUpdater([string]$Compiler, [string]$PublicKey, [string]$Version, [string]$Work) {
    if ($Version -cnotmatch '\A(?:0|[1-9][0-9]{0,5})(?:\.(?:0|[1-9][0-9]{0,5})){2}\z') { throw 'Invalid portable version.' }
    $modulus = [Convert]::ToHexString((Read-UpdatePublisher $PublicKey).Modulus)
    $trust = Join-Path $Work 'PortableTrust.zan'
    $exe = Join-Path $Work 'ZanMindUpdate.exe'
    [IO.File]::WriteAllText($trust, @"
class PortableTrust {
    public const string Modulus = "$modulus";
    public const string Floor = "$Version";
}
"@)
    & $Compiler (Join-Path $PSScriptRoot 'Update.zan') $trust --auto-stdlib --publish --strip -o $exe
    if ($LASTEXITCODE -or !(Test-Path -LiteralPath $exe -PathType Leaf)) { throw 'Updater build failed.' }
    [IO.File]::WriteAllText((Join-Path $Work 'portable.version'), $Version)
}

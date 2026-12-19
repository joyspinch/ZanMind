# Windows policy shared by the standalone installer and the release gate.
function Open-WindowsSigning([string]$Path) {
    # Keep a read share until packaging finishes. The SDK reopens the same file.
    $stream = $document = $null
    try {
        $file = Get-Item -LiteralPath $Path -Force -ErrorAction Stop
        if ($file -isnot [IO.FileInfo]) { throw 'Expected a file.' }
        $stream = [IO.File]::OpenRead($file.FullName)
        $bytes = [byte[]]::new($stream.Length)
        $stream.ReadExactly($bytes, 0, $bytes.Length)
        $text = [Text.UTF8Encoding]::new($false, $true).GetString($bytes)
        if ($text.StartsWith([string][char]0xfeff, [StringComparison]::Ordinal)) { $text = $text.Substring(1) }
        # JsonDocument preserves the root kind, duplicate fields and exact spelling.
        $document = [Text.Json.JsonDocument]::Parse($text)
        $options = @{}
        if ($document.RootElement.ValueKind -ne 'Null') {
            foreach ($item in $document.RootElement.EnumerateObject()) {
                if ($item.Name -cnotmatch '\A(?:thumbprint|timestamp)\z' -or $options.ContainsKey($item.Name) -or
                    $item.Value.ValueKind -ne 'String') { throw 'Invalid signing option.' }
                $options[$item.Name] = $item.Value.GetString()
            }
        }
        if ($options.Count -and $options.thumbprint -cnotmatch '\A[0-9a-fA-F]{40}\z') { throw 'Invalid thumbprint.' }
        if ($options.ContainsKey('timestamp') -and
            ($options.timestamp -cnotmatch '\Ahttps?://[A-Za-z0-9.-]+(?::[0-9]+)?(?:/[A-Za-z0-9._~/-]*)?\z' -or
             ![Uri]::IsWellFormedUriString($options.timestamp, 'Absolute'))) { throw 'Invalid timestamp.' }
        return [pscustomobject]@{ Path=$file.FullName; Thumbprint=$options.thumbprint; Stream=$stream }
    } catch {
        if ($stream) { $stream.Dispose() }
        throw 'Invalid Windows signing configuration. Expected UTF-8 JSON null, {}, or a certificate thumbprint and optional timestamp URL.'
    } finally {
        if ($document) { $document.Dispose() }
    }
}

function Get-ReleaseHash([string]$File) {
    $stream = [IO.File]::OpenRead($File)
    try { [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)).ToLowerInvariant() }
    finally { $stream.Dispose() }
}

function Read-ReleaseVersion([string]$File, [string]$ExpectedHash) {
    $bytes = [IO.File]::ReadAllBytes($File)
    $version = [Text.Encoding]::UTF8.GetString($bytes).TrimStart([char]0xfeff).Trim()
    if ($version -cnotmatch '\A[0-9]+\.[0-9]+\.[0-9]+\z' -or
        [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($bytes)) -ne $ExpectedHash) {
        throw 'Invalid or changed release version.'
    }
    return $version
}

function Get-SourceFingerprint([string]$Directory, [switch]$Package) {
    # Ordinal relative names bind additions, removals and renames to the digest.
    # Never export the source directory, file timestamps or machine-specific separators.
    $files = [Collections.Generic.List[string]]::new()
    if ($Package) {
        $files.Add('zan.pkg')
        $roots = @('src')
        if ([IO.Directory]::Exists("$Directory/skins")) { $roots += 'skins' }
    } else { $roots = @('.') }
    foreach ($dir in $roots) {
        foreach ($file in [IO.Directory]::EnumerateFiles("$Directory/$dir", '*', 'AllDirectories')) {
            $files.Add([IO.Path]::GetRelativePath($Directory, $file).Replace('\','/'))
        }
    }
    if (!$files.Count -or ($Package -and $files.Count -eq 1)) { throw 'Missing SDK source files.' }
    $files.Sort([StringComparer]::Ordinal)
    $list = [Text.StringBuilder]::new()
    foreach ($name in $files) {
        $hash = Get-ReleaseHash "$Directory/$name"
        $null = $list.Append("$hash  $name`n")
    }
    [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData([Text.Encoding]::UTF8.GetBytes($list.ToString()))).ToLowerInvariant()
}

function Resolve-SdkSource([string]$Project, [string[]]$Candidates, [string[]]$Markers) {
    foreach ($dir in $Candidates) {
        if (!$dir) { continue }
        $path = [IO.Path]::GetFullPath($dir, $Project)
        if (![IO.Directory]::Exists($path)) { continue }
        if ($Markers | Where-Object { ![IO.File]::Exists("$path/$_") }) { continue }
        return $path
    }
    throw 'Missing SDK source tree.'
}

function Add-SdkInputs($Entries, [string]$CompilerPath, [string]$Project) {
    $bin = Split-Path -Parent $CompilerPath
    $sdkRoot = Split-Path -Parent $bin
    $Entries['sdk/compiler'] = Get-ReleaseHash $CompilerPath
    $Entries['sdk/VERSION'] = Get-ReleaseHash "$sdkRoot/VERSION"
    foreach ($file in 'sdk-bootstrap-candidate.json','sdk-manifest.json') {
        if ([IO.File]::Exists("$sdkRoot/$file")) { $Entries["sdk/$file"] = Get-ReleaseHash "$sdkRoot/$file" }
    }
    foreach ($file in 'ld.lld.exe','ld.exe','LLVM-C.dll','llvm-ar.exe','zan-gui-aot.exe') {
        if ([IO.File]::Exists("$bin/$file")) { $Entries["sdk/toolchain/$file"] = Get-ReleaseHash "$bin/$file" }
    }
    foreach ($name in 'zan_installer.py','zan_windows_installer.py') {
        $Entries["sdk/$name"] = Get-ReleaseHash "$sdkRoot/scripts/$name"
    }
    # --auto-stdlib searches project and parent stores before compiler stores.
    # Reject shadow copies instead of attesting to the wrong SDK package.
    $stores = @('packages','.zan-packages','../packages','../.zan-packages','../../packages')
    $packages = 'Zan.Ai','Zan.AppUpdate','Zan.Data','Zan.Desktop','Zan.Diagnostics','Zan.Drawing',
        'Zan.Formats','Zan.Globalization','Zan.Gui','Zan.Gui.Markup','Zan.Gui.Testing','Zan.Gui.Workplace',
        'Zan.IO','Zan.Json','Zan.Linq','Zan.Net','Zan.Security','Zan.Text','Zan.Xml'
    foreach ($name in $packages) {
        foreach ($store in $stores) {
            $candidate = [IO.Path]::GetFullPath("$Project/$store/$name")
            if ([IO.Directory]::Exists($candidate) -and $candidate -notin "$bin\packages\$name","$sdkRoot\packages\$name") {
                throw "Ambiguous SDK package source for $name."
            }
        }
        if ([IO.Directory]::Exists("$bin/packages/$name")) {
            $Entries["sdk/bin/packages/$name"] = Get-SourceFingerprint "$bin/packages/$name" -Package
        } else {
            $Entries["sdk/packages/$name"] = Get-SourceFingerprint "$sdkRoot/packages/$name" -Package
        }
    }
    # build_app.ps1 resolves the icon separately, beside the compiler first.
    $icons = 'packages/Zan.Gui/src/Zan/Gui/icons/tabler.json'
    if ([IO.File]::Exists("$bin/$icons")) { $Entries["sdk/bin/$icons"] = Get-ReleaseHash "$bin/$icons" }
    else { $Entries["sdk/$icons"] = Get-ReleaseHash "$sdkRoot/$icons" }

    # Resolve relative overrides from the build working directory, not the caller's.
    $stdlib = Resolve-SdkSource $Project @($env:ZAN_STDLIB_DIR, 'stdlib', '../stdlib', '../../stdlib',
        "$bin/stdlib", "$sdkRoot/stdlib") @()
    $runtime = Resolve-SdkSource $Project @($env:ZAN_RUNTIME_SRC, "$bin/src/runtime", "$bin/runtime",
        "$sdkRoot/src/runtime", "$sdkRoot/runtime") @('Core/CoreAbi.zan','timer/rt_timer_abi.zan')
    $accel = Resolve-SdkSource $Project @($env:ZAN_ACCEL_SRC, "$runtime/../accel", "$bin/src/accel",
        "$bin/accel", "$sdkRoot/src/accel", "$sdkRoot/accel") @('HwCpu.zan','HwAes.zan')
    $Entries['sdk/stdlib'] = Get-SourceFingerprint $stdlib
    $Entries['sdk/runtime'] = Get-SourceFingerprint $runtime
    $Entries['sdk/accel'] = Get-SourceFingerprint $accel
}

function Get-ReleasePackages([string]$Directory, [bool]$Signed) {
    $files = @(Get-ChildItem -LiteralPath $Directory -Force)
    $msi = @($files | Where-Object Extension -eq '.msi')
    $zip = @($files | Where-Object Extension -eq '.zip')
    if ($msi.Count -ne 1 -or $zip.Count -ne [int](!$Signed) -or $files.Count -ne 2 * (1 + $zip.Count)) {
        throw 'Unexpected release inventory.'
    }
    $hashes = [ordered]@{}
    foreach ($file in ($msi + $zip)) {
        $hash = Get-ReleaseHash $file.FullName
        if ((Get-Content -LiteralPath ($file.FullName+'.sha256') -Raw).Trim() -cne "$hash  $($file.Name)") {
            throw 'Invalid package checksum.'
        }
        $hashes[$file.Name] = $hash
    }
    return $hashes
}

function Assert-ReleaseSigner([string]$File, [string]$Thumbprint) {
    $signature = Get-AuthenticodeSignature -LiteralPath $File
    if ($signature.Status -ne 'Valid' -or $signature.SignatureType -ne 'Authenticode' -or
        $signature.SignerCertificate.Thumbprint -ne $Thumbprint) {
        throw 'Missing, untrusted or unexpected release signer.'
    }
}

function Assert-SignedProgram([string]$Original, [string]$Signed) {
    # SignTool may change only the PE checksum, certificate directory and
    # appended, 8-byte aligned certificate table of the tested PE32+ image.
    $beforeBytes = [IO.File]::ReadAllBytes($Original)
    $afterBytes = [IO.File]::ReadAllBytes($Signed)
    $header = [BitConverter]::ToInt32($beforeBytes, 60) + 24
    $cert = $header + 112 + 4 * 8
    $aligned = ($beforeBytes.Length + 7) -band (-8)
    if ([BitConverter]::ToUInt16($beforeBytes, $header) -ne 0x20b -or
        [BitConverter]::ToInt64($beforeBytes, $cert) -ne 0 -or
        [BitConverter]::ToUInt32($afterBytes, $cert) -ne $aligned -or
        $afterBytes.Length -le $aligned -or
        [BitConverter]::ToUInt32($afterBytes, $cert+4) -ne ($afterBytes.Length - $aligned)) {
        throw 'Unexpected signed PE layout.'
    }
    [Array]::Copy($beforeBytes, $header+64, $afterBytes, $header+64, 4)
    [Array]::Clear($afterBytes, $cert, 8)
    [Array]::Resize[byte]([ref]$afterBytes, $aligned)
    [Array]::Resize[byte]([ref]$beforeBytes, $aligned)
    if (![Linq.Enumerable]::SequenceEqual[byte]($beforeBytes, $afterBytes)) { throw 'Signed program differs from tested executable.' }
}

function Assert-SignedInstaller([string]$Msi, [string]$Thumbprint, [string]$Original, $Inputs) {
    Assert-ReleaseSigner $Msi $Thumbprint
    $wix = $env:ZAN_WIX
    if (!$wix) {
        $local = Join-Path (Split-Path -Parent $Original) 'tools/wix/wix.exe'
        $wix = if (Test-Path -LiteralPath $local -PathType Leaf) { $local } else { 'wix' }
    }
    $scratch = [IO.Directory]::CreateTempSubdirectory('zan-msi-')
    try {
        $cab = Join-Path $scratch.FullName 'cab'
        & $wix msi decompile $Msi -x $cab -o (Join-Path $scratch.FullName 'payload.wxs')
        if ($LASTEXITCODE) { throw 'Cannot verify signed MSI contents.' }
        $files = @(Get-ChildItem -LiteralPath $cab -Recurse -File -Force)
        $docs = @($Inputs['README.md'], $Inputs['PRIVACY.md'])
        $payload = $null
        $remaining = [Collections.Generic.List[string]]::new([string[]]$docs)
        foreach ($file in $files) {
            if ($remaining.Remove((Get-ReleaseHash $file.FullName))) { continue }
            if ($payload) { throw 'Unexpected signed MSI payload.' }
            $payload = $file.FullName
        }
        if (!$payload -or $remaining.Count) { throw 'Unexpected signed MSI payload.' }
        # WiX may extract files by MSI identifier, without their original extension.
        $exe = Join-Path $scratch.FullName 'ZanMind.exe'
        [IO.File]::Copy($payload, $exe)
        Assert-ReleaseSigner $exe $Thumbprint
        Assert-SignedProgram $Original $exe
    } finally { $scratch.Delete($true) }
}

function Test-PortablePackage([string]$Archive, [string]$TestedHash, $Inputs, [string]$Version) {
    $expected = @{
        'ZanMind.exe'=$TestedHash; 'README.md'=$Inputs['README.md']; 'PRIVACY.md'=$Inputs['PRIVACY.md']
    }
    if ($Inputs['portable/publicKey']) {
        $expected['portable.version'] = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData(
            [Text.Encoding]::ASCII.GetBytes($Version))).ToLowerInvariant()
        $expected['ZanMindUpdate.exe'] = $null
    }
    $zip = [IO.Compression.ZipFile]::OpenRead($Archive)
    try {
        if ($zip.Entries.Count -ne $expected.Count) { throw 'Unexpected portable inventory.' }
        foreach ($name in $expected.Keys) {
            $entry = $zip.GetEntry($name)
            if (!$entry -or !$entry.Length) { throw "Missing portable file $name." }
            $stream = $entry.Open()
            try { $hash = [Convert]::ToHexString([Security.Cryptography.SHA256]::HashData($stream)).ToLowerInvariant() }
            finally { $stream.Dispose() }
            if ($name -eq 'ZanMindUpdate.exe') { $updater = $hash }
            elseif ($expected[$name] -cne $hash) { throw "Unexpected portable file $name." }
        }
        return $updater
    } finally { $zip.Dispose() }
}

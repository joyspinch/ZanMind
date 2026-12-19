#requires -Version 7.0
# Manual, local export. Keep all user-supplied values out of console messages.
$ErrorActionPreference = 'Stop'

function Get-LocalPath([string]$Path, [switch]$NewFile) {
    # Reject network/device paths and alternate streams before touching the filesystem.
    if ([string]::IsNullOrWhiteSpace($Path) -or $Path -match '^[\\/]{2}' -or
        ($IsWindows -and ($Path -replace '^[A-Za-z]:[\\/]', '').Contains(':'))) {
        throw 'Invalid path'
    }
    $full = [IO.Path]::GetFullPath($Path, $PWD.ProviderPath)
    $root = [IO.Path]::GetPathRoot($full)
    if ($root -match '^[\\/]{2}' -or [IO.DriveInfo]::new($root).DriveType -notin 'Fixed', 'Removable') {
        throw 'Local disk required'
    }
    # Inspect parents first so a junction cannot silently redirect a read or write.
    $current = $root
    $existing = if ($NewFile) { [IO.Path]::GetDirectoryName($full) } else { $full }
    foreach ($part in $existing.Substring($root.Length).Split([IO.Path]::DirectorySeparatorChar)) {
        if (!$part) { continue }
        $current = [IO.Path]::Combine($current, $part)
        $attributes = [IO.File]::GetAttributes($current)
        if ($attributes -band ([IO.FileAttributes]::ReparsePoint -bor [IO.FileAttributes]::Offline)) {
            throw 'Redirected or offline file'
        }
    }
    return $full
}

function Read-Metadata([string]$Path, [int]$Limit) {
    $file = [IO.File]::OpenRead((Get-LocalPath $Path))
    try {
        if ($file.Length -gt $Limit) { throw 'Oversized metadata' }
        $reader = [IO.StreamReader]::new($file, [Text.UTF8Encoding]::new($false, $true))
        try { return $reader.ReadToEnd() } finally { $reader.Dispose() }
    } finally { $file.Dispose() }
}

try {
    # Parse inside the error boundary. Parameter binding errors can echo raw input.
    $failure = 'Invalid arguments. Use -OutFile FILE.json [-AppDir DIR] [-ReleaseDir DIR] [-ErrorCount N].'
    $options = @{}
    for ($i = 0; $i -lt $args.Count; $i += 2) {
        $key = $args[$i]
        if ($key -notin '-OutFile', '-AppDir', '-ReleaseDir', '-ErrorCount' -or
            $options.ContainsKey($key) -or $i + 1 -ge $args.Count -or
            [string]::IsNullOrWhiteSpace($args[$i + 1])) { throw $failure }
        $options[$key] = $args[$i + 1]
    }
    if ($options['-OutFile'] -notmatch '\.json\z') { throw $failure }
    if ($options.ContainsKey('-ErrorCount')) {
        if ($options['-ErrorCount'] -cnotmatch '\A(0|[1-9][0-9]{0,9})\z') { throw $failure }
        $count = [int]$options['-ErrorCount']
    }

    $failure = 'Invalid local output location.'
    $output = Get-LocalPath $options['-OutFile'] -NewFile
    $project = [IO.Path]::GetDirectoryName($PSScriptRoot)
    $failure = 'Missing or invalid application version.'
    $versionPattern = '\A[0-9]{1,5}\.[0-9]{1,5}\.[0-9]{1,5}\z'
    $version = (Read-Metadata ([IO.Path]::Combine($project, 'VERSION')) 32).TrimEnd("`r", "`n")
    if ($version -cnotmatch $versionPattern) { throw $failure }

    $failure = 'Cannot read the local ZanMind executable.'
    $app = $options['-AppDir'] ?? [IO.Path]::Combine($project, 'build')
    $name = if ($IsWindows) { 'ZanMind.exe' } else { 'ZanMind' }
    $binary = [IO.File]::OpenRead((Get-LocalPath ([IO.Path]::Combine($app, $name))))
    try {
        $size = $binary.Length
        if (!$size) { throw $failure }
        $sha = [Security.Cryptography.SHA256]::Create()
        try { $hash = [BitConverter]::ToString($sha.ComputeHash($binary)).Replace('-', '').ToLowerInvariant() }
        finally { $sha.Dispose() }
    } finally { $binary.Dispose() }

    $os = if ($IsWindows) { 'Windows' } elseif ($IsMacOS) { 'macOS' } else { 'Linux' }
    $report = [ordered]@{
        schemaVersion = 1
        system = [ordered]@{
            os = $os
            version = [Environment]::OSVersion.Version.ToString()
            architecture = [Runtime.InteropServices.RuntimeInformation]::OSArchitecture.ToString()
        }
        application = [ordered]@{ name = 'ZanMind'; version = $version }
        build = [ordered]@{ bytes = $size; sha256 = $hash }
    }
    if ($options.ContainsKey('-ReleaseDir')) {
        $failure = 'Invalid release metadata or version/checksum mismatch.'
        $path = [IO.Path]::Combine($options['-ReleaseDir'], 'release.json')
        $manifest = [Text.Json.JsonDocument]::Parse((Read-Metadata $path 1MB))
        try {
            $data = $manifest.RootElement
            $revision = $data.GetProperty('revision').GetString()
            $sdk = $data.GetProperty('sdkVersion').GetString()
            if ($data.GetProperty('version').GetString() -cne $version -or
                $data.GetProperty('testedExe').GetString() -cne $hash -or
                $revision -cnotmatch '\A[0-9a-f]{40}\z' -or $sdk -cnotmatch $versionPattern) {
                throw $failure
            }
            $report.build.revision = $revision
            $report.build.sdkVersion = $sdk
        } finally { $manifest.Dispose() }
    }
    if ($options.ContainsKey('-ErrorCount')) { $report.errorCount = $count }

    $failure = 'Cannot create report. Choose a new JSON file in an existing local directory.'
    $bytes = [Text.Encoding]::UTF8.GetBytes(($report | ConvertTo-Json -Depth 3) + "`n")
    $file = [IO.File]::Open($output, [IO.FileMode]::CreateNew, [IO.FileAccess]::Write, [IO.FileShare]::None)
    try { $file.Write($bytes, 0, $bytes.Length) } finally { $file.Dispose() }
    [Console]::WriteLine('ZanMind diagnostics exported.')
} catch {
    [Console]::Error.WriteLine($failure)
    exit 1
}

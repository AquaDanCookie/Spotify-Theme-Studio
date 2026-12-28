# Shared by install.ps1, uninstall.ps1 and install-themes.ps1.

function Find-Spicetify {
    $command = Get-Command spicetify -CommandType Application -ErrorAction SilentlyContinue | Select-Object -First 1
    if ($command) { return $command.Source }
    $default = Join-Path $env:LOCALAPPDATA 'spicetify\spicetify.exe'
    if (Test-Path -LiteralPath $default -PathType Leaf) { return $default }
    return $null
}

function Get-SpicetifyConfig([string]$Spicetify) {
    # Spicetify prints UTF-8; the default console encoding breaks accented user names.
    $previous = [Console]::OutputEncoding
    try {
        [Console]::OutputEncoding = New-Object System.Text.UTF8Encoding $false
        return (& $Spicetify -c | Select-Object -Last 1).Trim()
    } finally {
        [Console]::OutputEncoding = $previous
    }
}

function Test-ExtensionEnabled([string]$Config, [string]$Name) {
    if (-not (Test-Path -LiteralPath $Config)) { return $false }
    $pattern = '^\s*extensions\s*=.*' + [regex]::Escape($Name)
    return [bool](Get-Content -LiteralPath $Config -Encoding UTF8 | Where-Object { $_ -match $pattern })
}

function Test-StoreSpotify([string]$Config) {
    $folders = @(Join-Path $env:APPDATA 'Spotify')
    if (Test-Path -LiteralPath $Config) {
        foreach ($line in Get-Content -LiteralPath $Config -Encoding UTF8) {
            if ($line -match '^\s*spotify_path\s*=\s*(.+?)\s*$' -and $Matches[1] -notmatch 'SpotifyAB\.SpotifyMusic') { $folders += $Matches[1] }
        }
    }
    foreach ($folder in $folders) {
        if (Test-Path -LiteralPath (Join-Path $folder 'Spotify.exe')) { return $false }
    }
    return Test-Path -Path (Join-Path $env:LOCALAPPDATA 'Packages\SpotifyAB.SpotifyMusic_*')
}

function Stop-Studio([string]$Studio) {
    # Only the Studio and its covers helper run from this Python folder.
    $prefix = "$Studio\python\"
    $running = @(Get-CimInstance Win32_Process -Filter "Name = 'python.exe' OR Name = 'pythonw.exe'" |
            Where-Object { $_.ExecutablePath -and $_.ExecutablePath.StartsWith($prefix, [StringComparison]::OrdinalIgnoreCase) })
    foreach ($process in $running) {
        # Not the whole process tree: Spotify and the browser are children of the server.
        $converters = @(Get-CimInstance Win32_Process -Filter "Name = 'ffmpeg.exe' AND ParentProcessId = $($process.ProcessId)")
        foreach ($id in @($process.ProcessId) + @($converters | ForEach-Object { $_.ProcessId })) {
            Stop-Process -Id $id -Force -ErrorAction SilentlyContinue
            Wait-Process -Id $id -Timeout 10 -ErrorAction SilentlyContinue
        }
    }
}

function Remove-Folder([string]$Path) {
    # Windows can keep DLLs locked for a moment after their process has ended.
    foreach ($attempt in 1..20) {
        if (-not (Test-Path -LiteralPath $Path)) { return }
        try {
            Remove-Item -LiteralPath $Path -Recurse -Force -ErrorAction Stop
            return
        } catch {
            if ($attempt -eq 20) { throw }
            Start-Sleep -Milliseconds 500
        }
    }
}

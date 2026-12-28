# Copies the Spicetify community themes and Spotify You into your Themes folder.
# Existing theme folders are kept; run with -Update to copy over them.
param([switch]$Update)

$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
. "$PSScriptRoot\common.ps1"

$spicetify = Find-Spicetify
if (-not $spicetify) {
    [Console]::Error.WriteLine('Spicetify was not found. Install it from https://spicetify.app first.')
    exit 1
}
$configDir = Split-Path -Parent (Get-SpicetifyConfig $spicetify)
$themesDir = Join-Path $configDir 'Themes'
New-Item -ItemType Directory -Force -Path $themesDir, "$configDir\Extensions" | Out-Null

function Copy-Theme([string]$Source, [string]$Name) {
    $target = Join-Path $themesDir $Name
    if ((Test-Path -LiteralPath $target) -and -not $Update) {
        Write-Host "kept    $Name"
        return
    }
    New-Item -ItemType Directory -Force -Path $target | Out-Null
    Get-ChildItem -LiteralPath $Source -Force | Copy-Item -Destination $target -Recurse -Force
    Write-Host "copied  $Name"
}

function Get-Repository([string]$Name, [string]$Folder) {
    # The zip download avoids a git requirement, which Windows does not ship.
    Invoke-WebRequest -UseBasicParsing "https://github.com/$Name/archive/HEAD.zip" -OutFile "$Folder.zip"
    [IO.Compression.ZipFile]::ExtractToDirectory("$Folder.zip", $Folder)
    return (Get-ChildItem -LiteralPath $Folder -Directory | Select-Object -First 1).FullName
}

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
Add-Type -AssemblyName System.IO.Compression.FileSystem
$work = Join-Path ([IO.Path]::GetTempPath()) ('themes-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
New-Item -ItemType Directory -Path $work | Out-Null
try {
    $community = Get-Repository 'spicetify/spicetify-themes' "$work\community"
    $you = Get-Repository 'AquaDanCookie/Spotify-You' "$work\you"

    foreach ($source in Get-ChildItem -LiteralPath $community -Directory) {
        if ($source.Name.StartsWith('_')) { continue }
        if (Test-Path -LiteralPath "$($source.FullName)\color.ini") { Copy-Theme $source.FullName $source.Name }
    }
    Copy-Theme "$you\SpotifyYou" 'SpotifyYou'
    Copy-Item -LiteralPath "$you\Extensions\spotifyYouDynamic.js" -Destination "$configDir\Extensions" -Force
} finally {
    Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}

# theme.js and asset folders (Dribbblish, StarryNight, Turntable) need these flags.
& $spicetify config inject_css 1 replace_colors 1 inject_theme_js 1 overwrite_assets 1
if ($LASTEXITCODE -eq 0) { & $spicetify config extensions spotifyYouDynamic.js }
if ($LASTEXITCODE -ne 0) {
    [Console]::Error.WriteLine('The themes were copied, but Spicetify could not save its settings. See its message above.')
    exit 1
}

Write-Host 'Done. Open Spotify Theme Studio, pick a theme and press Apply.'
exit 0

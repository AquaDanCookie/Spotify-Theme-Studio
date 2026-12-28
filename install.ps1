# Installs Spotify Theme Studio for the current user. No administrator rights are needed.
$ErrorActionPreference = 'Stop'
$here = $PSScriptRoot
$studio = Join-Path $env:LOCALAPPDATA 'Spotify Theme Studio'

if (-not (Test-Path -LiteralPath "$here\python\python.exe")) {
    [Console]::Error.WriteLine("The python folder is missing. Extract the whole Windows zip from`n" +
        'https://github.com/AquaDanCookie/Spotify-Theme-Studio/releases and run install.cmd there.')
    exit 1
}
. "$here\scripts\common.ps1"
$spicetify = Find-Spicetify
if (-not $spicetify) {
    [Console]::Error.WriteLine('Spicetify was not found. Install it from https://spicetify.app first.')
    exit 1
}
$config = Get-SpicetifyConfig $spicetify
$configDir = Split-Path -Parent $config

$startupLink = Join-Path ([Environment]::GetFolderPath('Startup')) 'Spotify Animated Covers.lnk'
$menuLink = Join-Path ([Environment]::GetFolderPath('Programs')) 'Spotify Theme Studio.lnk'

function New-Shortcut([string]$Path, [string]$Target, [string]$Arguments, [string]$Folder, [string]$Description) {
    $link = (New-Object -ComObject WScript.Shell).CreateShortcut($Path)
    $link.TargetPath = $Target
    $link.Arguments = $Arguments
    $link.WorkingDirectory = $Folder
    $link.IconLocation = "$studio\web\favicon.ico"
    $link.Description = $Description
    $link.Save()
}

Stop-Studio $studio
foreach ($old in 'python', 'web', 'scripts') {
    if (Test-Path -LiteralPath "$studio\$old") { Remove-Item -LiteralPath "$studio\$old" -Recurse -Force }
}
New-Item -ItemType Directory -Force -Path "$studio\animated-covers", "$configDir\Extensions" | Out-Null
Copy-Item -LiteralPath "$here\python", "$here\web", "$here\scripts" -Destination $studio -Recurse -Force
Copy-Item -LiteralPath "$here\server.py", "$here\uninstall.ps1", "$here\uninstall.cmd" -Destination $studio -Force
Copy-Item -LiteralPath "$here\animated-covers\server.py" -Destination "$studio\animated-covers" -Force
Copy-Item -LiteralPath "$here\animated-covers\appleAnimatedCovers.js" -Destination "$configDir\Extensions" -Force
# Extracted downloads carry a mark that makes Windows ask again on every start.
Get-ChildItem -LiteralPath $studio -Recurse -File | Unblock-File

New-Shortcut $menuLink "$studio\python\python.exe" "-X utf8 `"$studio\server.py`" --open" $studio 'Preview and apply Spotify themes'

# Animated covers stay off until you switch them on in the Studio, which copies this link to Startup.
$helperLink = "$studio\animated-covers\Spotify Animated Covers.lnk"
New-Shortcut $helperLink "$studio\python\pythonw.exe" "-X utf8 `"$studio\animated-covers\server.py`"" "$studio\animated-covers" 'Animated covers helper for Spotify'
if (Test-Path -LiteralPath $startupLink) {
    Copy-Item -LiteralPath $helperLink -Destination $startupLink -Force
    Start-Process -FilePath "$studio\python\pythonw.exe" -ArgumentList "-X utf8 `"$studio\animated-covers\server.py`"" -WorkingDirectory "$studio\animated-covers"
}

if (-not (Get-Command ffmpeg -CommandType Application -ErrorAction SilentlyContinue) -and
    -not (Test-Path -LiteralPath "$env:LOCALAPPDATA\Microsoft\WinGet\Links\ffmpeg.exe")) {
    Write-Host 'To use animated covers, install ffmpeg: winget install Gyan.FFmpeg'
}
if (Test-ExtensionEnabled $config 'appleAnimatedCovers.js') {
    Write-Host "Animated covers are enabled: run 'spicetify apply' to load the new extension."
}
if (Test-StoreSpotify $config) {
    Write-Host 'Spotify is installed from the Microsoft Store, which Spicetify does not fully support.'
    Write-Host 'The Studio can show themes, but it cannot apply them until you replace it with the version from'
    Write-Host 'https://www.spotify.com/download/windows/'
}
Write-Host 'Installed. Open Spotify Theme Studio from the Start menu.'
exit 0

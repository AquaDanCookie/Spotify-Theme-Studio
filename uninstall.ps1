# Removes Spotify Theme Studio. Your themes are kept.
$ErrorActionPreference = 'Stop'
$studio = Join-Path $env:LOCALAPPDATA 'Spotify Theme Studio'
. "$PSScriptRoot\scripts\common.ps1"

Stop-Studio $studio
$links = @(
    (Join-Path ([Environment]::GetFolderPath('Startup')) 'Spotify Animated Covers.lnk'),
    (Join-Path ([Environment]::GetFolderPath('Programs')) 'Spotify Theme Studio.lnk')
)
foreach ($link in $links) {
    if (Test-Path -LiteralPath $link) { Remove-Item -LiteralPath $link -Force }
}

$spicetify = Find-Spicetify
if ($spicetify) {
    $config = Get-SpicetifyConfig $spicetify
    if (Test-ExtensionEnabled $config 'appleAnimatedCovers.js') {
        & $spicetify config extensions appleAnimatedCovers.js-
        & $spicetify apply
        if ($LASTEXITCODE -ne 0) { Write-Host "Run 'spicetify apply' yourself to finish removing the extension from Spotify." }
    }
    $extension = Join-Path (Split-Path -Parent $config) 'Extensions\appleAnimatedCovers.js'
    if (Test-Path -LiteralPath $extension) { Remove-Item -LiteralPath $extension -Force }
}

# This also removes the converted covers in animated-covers\cache.
if (Test-Path -LiteralPath $studio) { Remove-Item -LiteralPath $studio -Recurse -Force }
Write-Host 'Spotify Theme Studio was removed.'
exit 0

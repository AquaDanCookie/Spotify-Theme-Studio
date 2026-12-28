# Installs the Studio from $Folder, uses it over HTTP and removes it again.
# Uses the real Spicetify CLI, with "apply" and Spotify.exe replaced by stand-ins.
param([Parameter(Mandatory)][string]$Folder)

$ErrorActionPreference = 'Stop'
if ($env:GITHUB_ACTIONS -ne 'true') { throw 'This closes Spotify and changes the Start menu. It only runs on GitHub Actions.' }
$Folder = (Resolve-Path -LiteralPath $Folder).Path
$base = Join-Path $env:RUNNER_TEMP ('studio-' + [guid]::NewGuid().ToString('N').Substring(0, 8))
$work = Join-Path $base ('Zo' + [char]0xEB + ' test')
New-Item -ItemType Directory -Force "$work\Roaming\Spotify", "$work\Local", "$work\bin", "$work\real" | Out-Null

[Net.ServicePointManager]::SecurityProtocol = [Net.SecurityProtocolType]::Tls12
$ProgressPreference = 'SilentlyContinue'
$version = '2.46.7'
Invoke-WebRequest -UseBasicParsing "https://github.com/spicetify/cli/releases/download/v$version/spicetify-$version-windows-x64.zip" -OutFile "$work\spicetify.zip"
Expand-Archive -LiteralPath "$work\spicetify.zip" -DestinationPath "$work\real"
Add-Type -TypeDefinition (Get-Content -Raw "$PSScriptRoot\spicetify-shim.cs") -OutputAssembly "$work\bin\spicetify.exe" -OutputType ConsoleApplication -ReferencedAssemblies System, System.Core
Add-Type -TypeDefinition (Get-Content -Raw "$PSScriptRoot\fake-spotify.cs") -OutputAssembly "$work\Roaming\Spotify\Spotify.exe" -OutputType WindowsApplication
Set-Content "$work\Roaming\Spotify\prefs" 'app.last-launched-version="1.3.8.100"'
Set-Content "$work\apply.log" 'backup apply'

$env:APPDATA = "$work\Roaming"
$env:LOCALAPPDATA = "$work\Local"
$env:REAL_SPICETIFY = "$work\real\spicetify.exe"
$env:SPICETIFY_LOG = "$work\apply.log"
$env:PATH = "$work\bin;$env:PATH"

$api = 'http://127.0.0.1:8791'
$helper = 'http://127.0.0.1:8792'
$studio = "$work\Local\Spotify Theme Studio"
$config = "$work\Roaming\spicetify"
$startupLink = Join-Path ([Environment]::GetFolderPath('Startup')) 'Spotify Animated Covers.lnk'
$menuLink = Join-Path ([Environment]::GetFolderPath('Programs')) 'Spotify Theme Studio.lnk'

function Assert($Condition, [string]$Name) {
    if (-not $Condition) { throw "FAILED: $Name" }
    Write-Host "ok  $Name"
}
function Run-Cmd([string]$File, [string]$Arguments = '') {
    $process = Start-Process cmd.exe -ArgumentList "/d /c `"`"$File`" $Arguments <nul`"" -NoNewWindow -PassThru
    # -Wait would also wait for the covers helper that install.cmd starts. Reading Handle keeps ExitCode available.
    $null = $process.Handle
    if (-not $process.WaitForExit(240000)) { throw "FAILED: $File did not finish" }
    return $process.ExitCode
}
function Get-Health([string]$Url) {
    try { return Invoke-RestMethod "$Url" -TimeoutSec 2 } catch { return $null }
}
function Wait-Health([string]$Url) {
    foreach ($i in 1..40) {
        $answer = Get-Health $Url
        if ($answer) { return $answer }
        Start-Sleep -Milliseconds 500
    }
    throw "FAILED: $Url did not answer"
}
function Get-Token {
    $page = (Invoke-WebRequest -UseBasicParsing "$api/").Content
    if ($page -notmatch 'THEME_STUDIO_TOKEN = "([^"]+)"') { throw 'FAILED: no token in the page' }
    return $Matches[1]
}
function Post([string]$Path, $Body, [string]$Token) {
    $json = $Body | ConvertTo-Json -Compress
    try {
        $response = Invoke-WebRequest -UseBasicParsing -Method Post "$api$Path" -Body $json -ContentType 'application/json' -Headers @{ 'X-Theme-Studio-Token' = $Token } -TimeoutSec 60
        return @{ Status = [int]$response.StatusCode; Data = ($response.Content | ConvertFrom-Json) }
    } catch [Net.WebException] {
        # Windows PowerShell has already read the response stream, so rewind it.
        $stream = $_.Exception.Response.GetResponseStream()
        $stream.Position = 0
        $text = (New-Object IO.StreamReader $stream).ReadToEnd()
        return @{ Status = [int]$_.Exception.Response.StatusCode; Data = ($text | ConvertFrom-Json) }
    }
}
function Read-Config { return Get-Content -Raw -Encoding UTF8 "$config\config-xpui.ini" }

Assert ((Run-Cmd "$Folder\install.cmd") -eq 0) 'install.cmd succeeds'
Assert (Test-Path "$studio\python\pythonw.exe") 'Python is installed with the Studio'
Assert (Test-Path "$config\Extensions\appleAnimatedCovers.js") 'the extension is copied'
Assert (Test-Path $menuLink) 'the Start menu shortcut exists'
Assert (-not (Test-Path $startupLink)) 'animated covers start switched off'

Assert ((Run-Cmd "$Folder\scripts\install-themes.cmd") -eq 0) 'install-themes.cmd succeeds'
Assert ((Read-Config) -match '(?m)^inject_theme_js\s*=\s*1\s*$') 'install-themes sets the theme options'
Assert ((Read-Config) -match '(?m)^extensions\s*=.*spotifyYouDynamic\.js') 'install-themes enables the Spotify You extension'
Set-Content "$config\Themes\Ziro\color.ini" '[mine]'
Assert ((Run-Cmd "$studio\scripts\install-themes.cmd") -eq 0) 'install-themes.cmd runs from the installed folder'
Assert ((Get-Content "$config\Themes\Ziro\color.ini") -eq '[mine]') 'existing themes are kept'
Assert ((Run-Cmd "$studio\scripts\install-themes.cmd" '-Update') -eq 0) 'install-themes.cmd accepts -Update'
Assert ((Get-Content "$config\Themes\Ziro\color.ini").Count -gt 5) '-Update replaces theme files'

New-Item -ItemType Directory -Force "$config\Themes\Demo" | Out-Null
Set-Content "$config\Themes\Demo\color.ini" "[Base]`nmain = 121212`ntext = ffffff"
Set-Content "$config\Themes\Demo\user.css" 'body{}'
Set-ItemProperty "$config\Themes\Demo\user.css" IsReadOnly $true

Invoke-Item $menuLink
Wait-Health "$api/api/health" | Out-Null
Write-Host 'ok  the Start menu shortcut starts the server'
$themes = Invoke-RestMethod "$api/api/themes"
$names = @($themes.themes | ForEach-Object { $_.name })
Write-Host "    $($names -join ', ')"
Assert ($names -contains 'Demo' -and $names -contains 'SpotifyYou' -and $names -contains 'Dribbblish') 'the server lists the themes'
Assert ($themes.version -eq '1.3.8.100') 'the Spotify version is read from prefs'
Assert (-not $themes.running) 'Spotify is reported as closed'
Assert ((Post '/api/restart' @{} 'wrong').Status -eq 403) 'a request without the token is refused'
Assert ((Invoke-WebRequest -UseBasicParsing "$api/static/app.js").Headers['Content-Type'] -match 'javascript') 'app.js is served as JavaScript'
$token = Get-Token

$second = Start-Process "$studio\python\python.exe" -ArgumentList "-X utf8 `"$studio\server.py`"" -NoNewWindow -PassThru -Wait
Assert ($second.ExitCode -eq 0) 'a second start leaves the running server alone'

$first = Start-Process "$work\Roaming\Spotify\Spotify.exe" -PassThru
foreach ($main in '#0a0b0c', '#0d0e0f') {
    $result = Post '/api/apply' @{ theme = 'Demo'; scheme = 'Base'; colors = @{ main = $main } } $token
    Assert ($result.Status -eq 200 -and $result.Data.custom) "a custom copy is saved ($main) $($result.Data.error)"
    Assert ($result.Data.was_running) 'the running Spotify was found'
    Assert ((Get-Content -Raw "$config\Themes\Demo Custom\color.ini") -match "main = $($main.Substring(1))") 'the custom colours are written'
}
Assert $first.HasExited 'the old Spotify process was closed'
Assert (@(Get-Process Spotify).Count -eq 1) 'Spotify was started again once'
Assert ((Get-Content -Raw "$config\Themes\Demo\color.ini") -match 'main = 121212') 'the original theme is unchanged'
Assert ((Read-Config) -match '(?m)^current_theme\s*=\s*Demo Custom\s*$') 'current_theme is set'
Assert ((Read-Config) -match '(?m)^color_scheme\s*=\s*Custom\s*$') 'color_scheme is set'
Assert ((Get-Content $env:SPICETIFY_LOG)[-1] -eq 'apply --no-restart') 'spicetify apply is called'

Assert (Invoke-RestMethod "$api/api/features").animatedCovers.available 'animated covers are available'
$result = Post '/api/features' @{ animatedCovers = $true } $token
Assert ($result.Status -eq 200 -and $result.Data.animatedCovers.enabled -and $result.Data.animatedCovers.running) "the helper is switched on $($result.Data.error)"
Assert (Test-Path $startupLink) 'the helper starts at sign-in'
Assert ((Read-Config) -match '(?m)^extensions\s*=.*appleAnimatedCovers\.js') 'the extension is enabled'
$process = Get-Process -Id (Wait-Health "$helper/health").pid
Assert ($process.Path -eq "$studio\python\pythonw.exe" -and $process.MainWindowHandle -eq 0) 'the helper runs without a window'
$status = 0
try { Invoke-WebRequest -UseBasicParsing "$helper/lookup?key=a&album=b&artist=c" -Headers @{ Origin = 'https://example.com' } | Out-Null } catch { $status = [int]$_.Exception.Response.StatusCode }
Assert ($status -eq 403) 'the helper refuses other origins'
$addresses = @(Get-NetTCPConnection -State Listen -LocalPort 8791, 8792 | ForEach-Object { $_.LocalAddress } | Select-Object -Unique)
Assert (($addresses -join ',') -eq '127.0.0.1') 'both servers listen on 127.0.0.1 only'

& "$studio\python\python.exe" -X utf8 "$PSScriptRoot\convert.py" "$studio\animated-covers\server.py"
Assert ($LASTEXITCODE -eq 0) 'the helper converts a video and reaches Apple over HTTPS'

$result = Post '/api/features' @{ animatedCovers = $false } $token
Assert ($result.Status -eq 200 -and -not $result.Data.animatedCovers.running) 'the helper is switched off'
Assert (-not (Test-Path $startupLink) -and -not (Get-Health "$helper/health")) 'the helper is stopped and no longer starts at sign-in'
Assert ((Read-Config) -notmatch 'appleAnimatedCovers') 'the extension is disabled'

Post '/api/features' @{ animatedCovers = $true } $token | Out-Null
$oldPid = (Wait-Health "$helper/health").pid
Assert ((Run-Cmd "$Folder\install.cmd") -eq 0) 'installing over a running Studio succeeds'
Assert (@(Get-Process Spotify -ErrorAction SilentlyContinue).Count -eq 1) 'an update leaves Spotify open'
Assert ((Wait-Health "$helper/health").pid -ne $oldPid) 'an update restarts the helper'
Stop-Process -Id (Wait-Health "$helper/health").pid -Force
Start-Sleep 1
Invoke-Item $startupLink
Wait-Health "$helper/health" | Out-Null
Write-Host 'ok  the Startup shortcut starts the helper'

Get-Process Spotify | Stop-Process -Force
Start-Sleep 1
Rename-Item "$work\Roaming\Spotify" 'Spotify.off'
New-Item -ItemType Directory "$work\Local\Packages\SpotifyAB.SpotifyMusic_test" | Out-Null
Invoke-Item $menuLink
Wait-Health "$api/api/health" | Out-Null
$result = Post '/api/apply' @{ theme = 'Demo'; scheme = 'Base' } (Get-Token)
Assert ($result.Status -eq 400 -and $result.Data.error -match 'Microsoft Store') "the Microsoft Store version is explained: $($result.Status) $($result.Data.error)"

Assert ((Run-Cmd "$studio\uninstall.cmd") -eq 0) 'uninstall.cmd succeeds'
Assert (-not (Test-Path $studio)) 'the Studio folder is gone'
Assert (-not (Test-Path $startupLink) -and -not (Test-Path $menuLink)) 'the shortcuts are gone'
Assert (-not (Test-Path "$config\Extensions\appleAnimatedCovers.js")) 'the extension file is gone'
Assert ((Read-Config) -notmatch 'appleAnimatedCovers') 'the extension is disabled'
Assert (-not (Get-Health "$api/api/health") -and -not (Get-Health "$helper/health")) 'both servers are stopped'
Assert (Test-Path "$config\Themes\Demo Custom\color.ini") 'themes are kept'
exit 0

@echo off
cd /d "%TEMP%"
rem The installed copy deletes its own folder. (goto) ends the batch file first, and the rest of the line still runs.
(goto) 2>nul & (powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" && set "code=0" || set "code=1") & (echo "%cmdcmdline:"=%" | find /i "%~nx0" >nul && pause) & call cmd /d /c exit %%code%%

@echo off
rem The installed copy deletes its own folder, so leave it and run the rest as one parsed line.
cd /d "%TEMP%"
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0uninstall.ps1" & (echo "%cmdcmdline:"=%" | find /i "%~nx0" >nul && pause) & exit /b

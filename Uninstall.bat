@echo off
cd /d "%~dp0"
echo Stopping PriceHound and removing its shortcuts. Your data is kept.
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launcher.ps1" stop
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launcher.ps1" unshortcut
echo Done. To remove PriceHound completely, delete this folder.
pause

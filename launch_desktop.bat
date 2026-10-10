@echo off
title PriceHound Gen 6 - Desktop App
cd /d "%~dp0"
echo [PriceHound Gen 6] Starting Desktop Client...
call backend\.venv\Scripts\python.exe -c "import webview" >nul 2>nul
if errorlevel 1 echo Installing pywebview, the desktop window component, one time ...
if errorlevel 1 call backend\.venv\Scripts\python.exe -m pip install pywebview
call backend\.venv\Scripts\python.exe desktop\app.py
pause

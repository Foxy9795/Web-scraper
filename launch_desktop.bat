@echo off
title PriceHound Gen 6 — Desktop App
cd /d "%~dp0"
echo [PriceHound Gen 6] Starting Desktop Client...
call backend\.venv\Scripts\python.exe desktop\app.py
pause

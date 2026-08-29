@echo off
title PriceHound Gen 6 — Master Launcher
cd /d "%~dp0"
echo ========================================================
echo   🐕 PriceHound Gen 6 — Autonomous Price Intelligence
echo ========================================================
echo Starting Backend Server on http://127.0.0.1:8000 ...
start "PriceHound Backend" cmd /c "launch_backend.bat"

echo Starting Frontend UI on http://127.0.0.1:3000 ...
start "PriceHound Frontend" cmd /c "launch_frontend.bat"

echo Waiting 5 seconds for services to boot...
timeout /t 5 /nobreak >nul

echo Starting Desktop Companion Window...
start "PriceHound Desktop" cmd /c "launch_desktop.bat"

echo ========================================================
echo   All PriceHound Gen 6 components successfully booted!
echo   Open Browser at: http://127.0.0.1:3000
echo   API Swagger Docs: http://127.0.0.1:8000/docs
echo ========================================================

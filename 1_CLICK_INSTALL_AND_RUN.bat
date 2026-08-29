@echo off
title PriceHound Gen 6 — Portable 1-Click Launcher
cd /d "%~dp0"

echo ================================================================
echo   🐕 PRICEHOUND GEN 6 — PORTABLE USB 1-CLICK LAUNCHER
echo ================================================================
echo.

if not exist "%~dp0PriceHound_Codebase" (
    echo [ERROR] PriceHound_Codebase directory not found on this drive!
    pause
    exit /b 1
)

echo [1/3] Checking environment prerequisites...
python --version >nul 2>&1
if errorlevel 1 (
    echo [!] Warning: Python not found in system PATH. Please ensure Python 3.10+ is installed.
) else (
    echo [✓] Python is available.
)

node --version >nul 2>&1
if errorlevel 1 (
    echo [!] Warning: Node.js not found in system PATH. Please ensure Node.js 18+ is installed for Frontend.
) else (
    echo [✓] Node.js is available.
)

echo.
echo [2/3] Booting Backend Server (FastAPI on port 8000)...
start "PriceHound Backend" /D "%~dp0PriceHound_Codebase" cmd /c launch_backend.bat

echo Waiting 4 seconds for backend initialization...
timeout /t 4 /nobreak >nul

echo [3/3] Booting Frontend Server (Next.js on port 3000)...
start "PriceHound Frontend" /D "%~dp0PriceHound_Codebase" cmd /c launch_frontend.bat

echo.
echo ================================================================
echo   🚀 All PriceHound Gen 6 services are launching!
echo.
echo   - Frontend Dashboard: http://localhost:3000
echo   - Project Bundles:   http://localhost:3000/groups
echo   - Backend Swagger:   http://127.0.0.1:8000/docs
echo   - Backend Health:    http://127.0.0.1:8000/health
echo ================================================================
echo.
pause

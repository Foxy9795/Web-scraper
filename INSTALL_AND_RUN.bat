@echo off
setlocal enabledelayedexpansion
title PriceHound Gen 6 — 1-Click Setup & Launcher
cd /d "%~dp0"

echo ==============================================================================
echo   🐕 Welcome to PriceHound Gen 6 — Autonomous Price Intelligence System
echo ==============================================================================
echo.

:: 1. Check for Python
echo [1/4] Checking Python environment...
set PYTHON_CMD=
where python >nul 2>nul && set PYTHON_CMD=python
if not defined PYTHON_CMD (
    where py >nul 2>nul && set PYTHON_CMD=py
)
if not defined PYTHON_CMD (
    where python3 >nul 2>nul && set PYTHON_CMD=python3
)

if not defined PYTHON_CMD (
    echo [ERROR] Python is not found in your system PATH!
    echo Please download and install Python 3.10+ from https://www.python.org/downloads/
    echo (Make sure to check "Add Python to PATH" during installation)
    pause
    exit /b 1
)

echo    Found: %PYTHON_CMD%
%PYTHON_CMD% --version

:: 2. Check for Node.js
echo.
echo [2/4] Checking Node.js & npm environment...
where npm >nul 2>nul
if %ERRORLEVEL% neq 0 (
    echo [ERROR] Node.js / npm is not found in your system PATH!
    echo Please download and install Node.js (LTS version) from https://nodejs.org/
    pause
    exit /b 1
)
node --version
npm --version

:: 3. Setup Backend Virtual Environment
echo.
echo [3/4] Setting up Backend dependencies...
cd /d "%~dp0backend"
if not exist ".venv" (
    echo    Creating Python virtual environment in backend\.venv ...
    %PYTHON_CMD% -m venv .venv
)

if exist ".venv\Scripts\python.exe" (
    set VENV_PY=".venv\Scripts\python.exe"
    set VENV_PIP=".venv\Scripts\pip.exe"
) else (
    set VENV_PY=python
    set VENV_PIP=pip
)

echo    Installing / verifying Python packages from requirements.txt ...
%VENV_PIP% install -q --upgrade pip
%VENV_PIP% install -q -r requirements.txt
echo    Backend packages verified!
echo    Downloading the scraper browsers (Camoufox + Chromium, one-time, a few hundred MB) ...
%VENV_PY% scripts\install_browsers.py || echo    Browser download skipped: the scraper still works, it just skips its browser layers. Retry: python scripts\install_browsers.py

:: 4. Setup Frontend Dependencies
echo.
echo [4/4] Setting up Frontend dependencies...
cd /d "%~dp0frontend"
if not exist "node_modules" (
    echo    Installing frontend npm packages (this might take a minute on first run)...
    call npm ci --legacy-peer-deps
) else (
    echo    Frontend node_modules present.
)
echo    Frontend verified!

:: 5. Launch Backend & Frontend
echo.
echo ==============================================================================
echo   🚀 Launching PriceHound Servers...
echo ==============================================================================
cd /d "%~dp0"

echo Starting FastAPI Backend on http://127.0.0.1:8000 ...
start "PriceHound Backend Server" cmd /k "cd /d "%~dp0backend" && .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8000 --reload"

echo Starting Next.js Frontend on http://localhost:3000 ...
start "PriceHound Frontend UI" cmd /k "cd /d "%~dp0frontend" && npm run dev"

echo.
echo ==============================================================================
echo   ✅ PriceHound is launching!
echo   👉 Open http://localhost:3000 in your browser.
echo ==============================================================================
timeout /t 3 >nul

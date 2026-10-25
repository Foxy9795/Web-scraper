@echo off
setlocal
title PriceHound Gen 6 - 1-Click Setup and Launcher
cd /d "%~dp0"

echo ==============================================================================
echo   Welcome to PriceHound Gen 6 - Autonomous Price Intelligence System
echo ==============================================================================
echo.

rem NOTE for editors: in a batch file an unescaped ampersand or a closing parenthesis inside an echo line
rem (especially inside an if block) breaks the script. Keep echo text free of them, or use goto labels.

:: ---------------------------------------------------------------- 1. Python
echo [1/4] Checking Python...
set "PYTHON_CMD="
for %%C in ("py -3" python python3) do (
    if not defined PYTHON_CMD (
        %%~C --version >nul 2>nul && set "PYTHON_CMD=%%~C"
    )
)
if not defined PYTHON_CMD goto :no_python
%PYTHON_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto :old_python
echo    Using: %PYTHON_CMD%
%PYTHON_CMD% --version

:: ---------------------------------------------------------------- 2. Node
echo.
echo [2/4] Checking Node.js and npm...
where npm >nul 2>nul
if errorlevel 1 goto :no_node
node --version
call npm --version

:: ---------------------------------------------------------------- 3. Backend
echo.
echo [3/4] Setting up the backend...
cd /d "%~dp0backend"
if exist ".venv\Scripts\python.exe" goto :venv_ready
echo    Creating the Python virtual environment in backend\.venv ...
%PYTHON_CMD% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :venv_failed
:venv_ready
echo    Installing the Python packages. The first run takes a few minutes ...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :pip_failed
echo    Backend packages installed.
echo.
echo    Downloading the scraper browsers: Camoufox and Chromium. One time, a few hundred MB ...
".venv\Scripts\python.exe" scripts\install_browsers.py
if errorlevel 1 echo    Browser download skipped. The scraper still works but skips its browser layers. Retry later with: python scripts\install_browsers.py

:: ---------------------------------------------------------------- 4. Frontend
echo.
echo [4/4] Setting up the frontend...
cd /d "%~dp0frontend"
if exist "node_modules" goto :frontend_ready
echo    Installing the npm packages. This takes a minute on the first run ...
call npm ci --legacy-peer-deps
if errorlevel 1 goto :npm_failed
:frontend_ready
echo    Frontend ready.

:: ---------------------------------------------------------------- 5. Ports free?
rem An older copy still running on these ports makes the new backend exit at once while the browser keeps talking to the OLD one.
netstat -ano | findstr /R /C:":8010 .*LISTENING" >nul
if not errorlevel 1 goto :port_8000_busy
netstat -ano | findstr /R /C:":3000 .*LISTENING" >nul
if not errorlevel 1 goto :port_3000_busy

:: ---------------------------------------------------------------- 6. Launch
echo.
echo ==============================================================================
echo   Launching PriceHound ...
echo ==============================================================================
cd /d "%~dp0"
echo Starting the backend on http://127.0.0.1:8010 ...
start "PriceHound Backend" /D "%~dp0backend" cmd /k ".venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010"
echo Starting the frontend on http://localhost:3000 ...
start "PriceHound Frontend" /D "%~dp0frontend" cmd /k "npm run dev"
echo.
echo ==============================================================================
echo   PriceHound is starting. Open http://localhost:3000 in your browser.
echo   To stop it, close the two server windows.
echo ==============================================================================
timeout /t 5 >nul
exit /b 0

:: ---------------------------------------------------------------- errors
:port_8000_busy
echo.
echo [ERROR] Port 8010 is already in use, most likely by an older PriceHound window that is still running.
echo Starting now would leave the old version answering, not this one.
echo Close the old server windows, or stop whatever uses the port:
echo     netstat -ano ^| findstr :8010
echo     taskkill /PID the-number-in-the-last-column /F
echo Then run this file again.
pause
exit /b 1

:port_3000_busy
echo.
echo [ERROR] Port 3000 is already in use, most likely by an older PriceHound window that is still running.
echo Close the old server windows, or stop whatever uses the port:
echo     netstat -ano ^| findstr :3000
echo     taskkill /PID the-number-in-the-last-column /F
echo Then run this file again.
pause
exit /b 1

:no_python
echo.
echo [ERROR] Python was not found.
echo Install Python 3.10 or newer from https://www.python.org/downloads/
echo and tick "Add Python to PATH" in the installer, then run this file again.
echo If Python is installed, the Microsoft Store shortcut may be shadowing it: turn off
echo "App execution aliases" for python.exe in Windows Settings.
pause
exit /b 1

:old_python
echo.
echo [ERROR] Python 3.10 or newer is required.
%PYTHON_CMD% --version
echo Install a newer Python from https://www.python.org/downloads/ and run this file again.
pause
exit /b 1

:no_node
echo.
echo [ERROR] Node.js and npm were not found.
echo Install the LTS version of Node.js from https://nodejs.org/ and run this file again.
pause
exit /b 1

:venv_failed
echo.
echo [ERROR] Could not create the Python virtual environment in backend\.venv
pause
exit /b 1

:pip_failed
echo.
echo [ERROR] Installing the Python packages failed. Scroll up to see the reason.
pause
exit /b 1

:npm_failed
echo.
echo [ERROR] Installing the frontend packages failed. Scroll up to see the reason.
pause
exit /b 1

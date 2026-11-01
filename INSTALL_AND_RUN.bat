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

rem Folder checks: a OneDrive folder syncs node_modules, the virtual environment and the database (errors and corruption), and a long path breaks some Windows file operations.
set "HERE=%~dp0"
echo "%HERE%" | findstr /i /c:"OneDrive" >nul
if not errorlevel 1 echo    WARNING: this folder is inside OneDrive. Syncing can break the install and damage the database. Move the folder to C:\PriceHound and run this file again.
if not "%HERE:~55,1%"=="" echo    WARNING: this folder path is long. If an install step fails with a path error, move the folder to C:\PriceHound.
rem Files from a downloaded zip carry a "from the internet" mark that makes Windows ask before running them. Only this folder's own .bat, .ps1 and .vbs files (and those in scripts) are unblocked.
powershell -NoProfile -Command "Get-ChildItem -Path '%HERE%*','%HERE%scripts\*' -Include *.bat,*.cmd,*.ps1,*.vbs -File -ErrorAction SilentlyContinue | Unblock-File" >nul 2>nul

:: ---------------------------------------------------------------- 1. Python
echo [1/4] Checking Python...
set "PYTHON_CMD="
for %%C in ("py -3.12" "py -3" python python3) do (
    if not defined PYTHON_CMD (
        %%~C --version >nul 2>nul && set "PYTHON_CMD=%%~C"
    )
)
if not defined PYTHON_CMD goto :no_python
%PYTHON_CMD% -c "import sys; sys.exit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>nul
if errorlevel 1 goto :old_python
echo    Using: %PYTHON_CMD%
%PYTHON_CMD% --version
%PYTHON_CMD% -c "import sys; sys.exit(0 if sys.version_info[:2] == (3, 12) else 1)" >nul 2>nul
if errorlevel 1 echo    NOTE: the tested package set is built for Python 3.12. Other versions may need to compile packages. Recommended: winget install -e --id Python.Python.3.12

:: ---------------------------------------------------------------- 2. Node
echo.
echo [2/4] Checking Node.js and npm...
where npm >nul 2>nul
if errorlevel 1 goto :no_node
node --version
call npm --version
node -e "process.exit(+process.versions.node.split('.')[0] >= 20 ? 0 : 1)" >nul 2>nul
if errorlevel 1 goto :old_node

:: ---------------------------------------------------------------- 3. Backend
echo.
echo [3/4] Setting up the backend...
cd /d "%~dp0backend"
if exist ".venv\Scripts\python.exe" goto :venv_ready
echo    Creating the Python virtual environment in backend\.venv ...
%PYTHON_CMD% -m venv .venv
if not exist ".venv\Scripts\python.exe" goto :venv_failed
:venv_ready
echo    Installing the Python packages. This downloads about 1 GB and takes 5 to 15 minutes, with no output until it finishes. Please wait ...
".venv\Scripts\python.exe" -m pip install -q --upgrade pip
".venv\Scripts\python.exe" -m pip install -q --no-deps -r requirements.lock.txt
if not errorlevel 1 goto :packages_ok
echo    The tested package set did not install. Trying requirements.txt ...
".venv\Scripts\python.exe" -m pip install -r requirements.txt
if errorlevel 1 goto :pip_failed
:packages_ok
".venv\Scripts\python.exe" -m pip install -q --no-deps -r requirements-optional.txt
if errorlevel 1 echo    An optional package was skipped. The program still works.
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

:: ---------------------------------------------------------------- 6. Launch
echo.
echo ==============================================================================
echo   Launching PriceHound ...
echo ==============================================================================
cd /d "%~dp0"
call "%~dp0PriceHound.bat" shortcut
echo.
echo A PriceHound shortcut is now on your Desktop and in the Start menu. It starts the program with no console window.
call "%~dp0PriceHound.bat" start
exit /b %errorlevel%

:: ---------------------------------------------------------------- errors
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

:old_node
echo.
echo    Node.js is too old. The dashboard needs Node 20 or newer. Install the LTS version from https://nodejs.org/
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

@echo off
title PriceHound
cd /d "%~dp0"
rem Usage: PriceHound.bat [start ^| stop ^| restart ^| status ^| open ^| shortcut]   (no argument = start and open the dashboard)
set "ACTION=%~1"
if "%ACTION%"=="" set "ACTION=start"
powershell -NoProfile -ExecutionPolicy Bypass -File "%~dp0scripts\launcher.ps1" %ACTION%
if errorlevel 1 pause

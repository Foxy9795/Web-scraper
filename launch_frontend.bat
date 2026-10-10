@echo off
title PriceHound Gen 6 - High-Speed Frontend
cd /d "%~dp0frontend"
echo [PriceHound Gen 6] Starting High-Speed Production Frontend on http://127.0.0.1:3000 ...
if not exist ".next" (
    echo [PriceHound Gen 6] Pre-building optimized production bundle...
    call npm run build
)
call npm run start
pause

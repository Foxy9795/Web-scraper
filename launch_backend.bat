@echo off
title PriceHound Gen 6 - Backend Server
cd /d "%~dp0backend"
echo [PriceHound Gen 6] Starting FastAPI backend on http://127.0.0.1:8010 ...
call .venv\Scripts\python.exe -m uvicorn app.main:app --host 127.0.0.1 --port 8010 --reload
pause

@echo off
cd /d "C:\Users\siddh\Desktop\Sid Project\Python\Claude\pricehound test\Web-scraper\backend"
".venv\Scripts\python.exe" -X utf8 scripts\run_overnight.py --phase %* --no-merge-pins >> overnight_stdout.log 2>&1

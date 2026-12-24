$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendVenvPy = Join-Path $Root "backend\.venv\Scripts\python.exe"
if (-not (Test-Path $BackendVenvPy)) {
    $BackendVenvPy = "C:\Users\siddh\Desktop\Sid Project\Python\ChatGPT\PriceHound\backend\.venv\Scripts\python.exe"
}

Write-Host "Starting PriceHound backend on http://127.0.0.1:8010 ..." -ForegroundColor Cyan
Start-Process -FilePath $BackendVenvPy -ArgumentList "run_server.py" -WorkingDirectory $Root

Write-Host "Starting PriceHound frontend on http://127.0.0.1:3010 ..." -ForegroundColor Cyan
Start-Process -FilePath "cmd.exe" -ArgumentList "/c", "npm run start -- -p 3010" -WorkingDirectory (Join-Path $Root "frontend")

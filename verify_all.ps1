$ErrorActionPreference = "Stop"
$Root = Split-Path -Parent $MyInvocation.MyCommand.Path
$BackendDir = Join-Path $Root "backend"
$FrontendDir = Join-Path $Root "frontend"
$ExtensionDir = Join-Path $Root "extension"

$VenvPy = Join-Path $BackendDir ".venv\Scripts\python.exe"
if (-not (Test-Path $VenvPy)) {
    $VenvPy = "C:\Users\siddh\Desktop\Sid Project\Python\ChatGPT\PriceHound\backend\.venv\Scripts\python.exe"
}

Write-Host "=== 1. Backend Rule 1 Dependency Check ===" -ForegroundColor Cyan
Push-Location $BackendDir
& $VenvPy verify_rule1_deps.py
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }

Write-Host "=== 2. Core Backend Pytest Suites ===" -ForegroundColor Cyan
& $VenvPy -m pytest tests/test_discover_and_diagnostics.py tests/test_image_scraping_hardening.py tests/test_scraping_engine_hardening.py tests/test_consolidation_fixes.py tests/test_arrivals_sweep.py tests/test_amazon_third_party_offer.py -q
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Pop-Location

Write-Host "=== 3. Chrome Extension Tests ===" -ForegroundColor Cyan
Push-Location $ExtensionDir
node --test tests/*.test.js
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Pop-Location

Write-Host "=== 4. Frontend Typecheck & Lint ===" -ForegroundColor Cyan
Push-Location $FrontendDir
npx tsc --noEmit
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
npm run lint
if ($LASTEXITCODE -ne 0) { exit $LASTEXITCODE }
Pop-Location

Write-Host "ALL CHECKS PASSED" -ForegroundColor Green

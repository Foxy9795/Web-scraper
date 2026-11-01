# Clean-install test: a fresh clone (no .venv, no node_modules, no .next, empty data folder) goes through the same steps as INSTALL_AND_RUN.bat, then the backend must answer /health.
# Usage: powershell -File scripts\clean_install_test.ps1 [-Source <repo path or url>] [-Work <empty folder>]
# Writes docs\coverage\clean_install_<date>.json (each step: ok, seconds, tail of its output). Contacts only PyPI and npm (package downloads); no store.
param(
    [string]$Source = (Split-Path $PSScriptRoot -Parent),
    [string]$Work = (Join-Path $env:TEMP ("ph_clean_" + (Get-Date -Format "yyyyMMdd_HHmmss"))),
    [string]$OutFile = (Join-Path (Split-Path $PSScriptRoot -Parent) ("docs\coverage\clean_install_" + (Get-Date -Format "yyyy-MM-dd") + ".json"))
)
$ErrorActionPreference = "Continue"
$steps = New-Object System.Collections.ArrayList
function Step($name, [scriptblock]$body) {
    $t = Get-Date
    $out = ""
    try { $out = (& $body 2>&1 | Out-String) ; $ok = ($LASTEXITCODE -eq 0 -or $null -eq $LASTEXITCODE) } catch { $out = $_.Exception.Message; $ok = $false }
    $tail = ($out -split "`n" | Select-Object -Last 8) -join "`n"
    [void]$steps.Add([ordered]@{ step = $name; ok = [bool]$ok; seconds = [math]::Round(((Get-Date) - $t).TotalSeconds, 1); tail = $tail.Trim() })
    Write-Host ("{0,-34} {1}  {2:N0}s" -f $name, $(if ($ok) { "OK  " } else { "FAIL" }), ((Get-Date) - $t).TotalSeconds)
    return $ok
}

New-Item -ItemType Directory -Force -Path $Work | Out-Null
$repo = Join-Path $Work "Web-scraper"
$py = Join-Path $repo "backend\.venv\Scripts\python.exe"
$ok = Step "git clone" { git clone --quiet $Source $repo }
if ($ok) { $ok = Step "python -m venv" { $pyc = (Get-Command py -ErrorAction SilentlyContinue); if ($pyc) { & py -3 -m venv (Join-Path $repo "backend\.venv") } else { & python -m venv (Join-Path $repo "backend\.venv") } } }
if ($ok) { $ok = Step "pip install lock (no deps)" { & $py -m pip install -q --upgrade pip; & $py -m pip install -q --no-deps -r (Join-Path $repo "backend\requirements.lock.txt") } }
if ($ok) { [void](Step "pip install optional" { & $py -m pip install -q --no-deps -r (Join-Path $repo "backend\requirements-optional.txt") }) }
if ($ok) { $ok = Step "import app.main" { Push-Location (Join-Path $repo "backend"); try { & $py -c "import app.main; print('import ok')" } finally { Pop-Location } } }
if ($ok) { $ok = Step "verify_rule1_deps" { Push-Location (Join-Path $repo "backend"); try { & $py verify_rule1_deps.py } finally { Pop-Location } } }
$data = Join-Path $Work "data"
$port = 18010
$proc = $null
if ($ok) {
    $ok = Step "backend answers /health" {
        $env:PRICEHOUND_DATA_DIR = $data
        $script:proc = Start-Process -FilePath $py -ArgumentList "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$port" -WorkingDirectory (Join-Path $repo "backend") -WindowStyle Hidden -PassThru `
            -RedirectStandardOutput (Join-Path $Work "backend.out.log") -RedirectStandardError (Join-Path $Work "backend.err.log")
        $t0 = Get-Date; $good = $false
        while (((Get-Date) - $t0).TotalSeconds -lt 120 -and -not $good) {
            Start-Sleep -Milliseconds 500
            try { $good = ((Invoke-WebRequest "http://127.0.0.1:$port/health" -UseBasicParsing -TimeoutSec 3).StatusCode -eq 200) } catch { $good = $false }
        }
        if (-not $good) { throw "no /health within 120 s; see backend.err.log: " + ((Get-Content (Join-Path $Work "backend.err.log") -Tail 6) -join " | ") }
        "health ok after {0:N0} s" -f ((Get-Date) - $t0).TotalSeconds
        $global:LASTEXITCODE = 0
    }
}
if ($proc) { Stop-Process -Id $proc.Id -Force -ErrorAction SilentlyContinue }
if ($ok) { $ok = Step "npm ci" { Push-Location (Join-Path $repo "frontend"); try { & npm ci --legacy-peer-deps --no-audit --no-fund } finally { Pop-Location } } }
if ($ok) { $ok = Step "next build" { Push-Location (Join-Path $repo "frontend"); $env:NEXT_PUBLIC_API_URL = "http://127.0.0.1:8010/api/v1"; try { & npm run build } finally { Pop-Location }; if (-not (Test-Path (Join-Path $repo "frontend\.next\BUILD_ID"))) { throw "no BUILD_ID" } } }
$result = [ordered]@{ date = (Get-Date -Format "s"); source = $Source; work = $Work; passed = ($steps | Where-Object { -not $_.ok }).Count -eq 0; steps = $steps }
New-Item -ItemType Directory -Force -Path (Split-Path $OutFile) | Out-Null
$result | ConvertTo-Json -Depth 5 | Set-Content -Path $OutFile -Encoding utf8
Write-Host ("RESULT: " + $(if ($result.passed) { "PASS" } else { "FAIL" }) + "  -> $OutFile")

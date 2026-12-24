# PriceHound launcher. Use through PriceHound.bat:  start (default) | stop | restart | status | open | shortcut
param([string]$Action = "start")

$ErrorActionPreference = "Stop"
$Root     = Split-Path -Parent $PSScriptRoot
$Backend  = Join-Path $Root "backend"
$Frontend = Join-Path $Root "frontend"
$ApiPort  = 8010
$WebPort  = 3010
$ApiUrl   = "http://127.0.0.1:$ApiPort"
$WebUrl   = "http://localhost:$WebPort"
$Python   = Join-Path $Backend ".venv\Scripts\python.exe"
$LogDir   = Join-Path $Backend "logs"
$Node     = (Get-Command node -ErrorAction SilentlyContinue).Source
$NextBin  = Join-Path $Frontend "node_modules\next\dist\bin\next"
New-Item -ItemType Directory -Force -Path $LogDir | Out-Null

# The owner's database lives in backend\data_app when it exists; a fresh install uses backend\data.
$DataDir = if (Test-Path (Join-Path $Backend "data_app")) { Join-Path $Backend "data_app" } else { Join-Path $Backend "data" }

$script:T0 = Get-Date
function Say($m, $c = "Gray") { if ($env:PH_TIMING) { $m = ("{0,5:N1}s {1}" -f ((Get-Date) - $script:T0).TotalSeconds, $m) }; Write-Host $m -ForegroundColor $c }

function Test-Port($port) {
    $c = New-Object System.Net.Sockets.TcpClient
    try { $iar = $c.BeginConnect("127.0.0.1", $port, $null, $null); return ($iar.AsyncWaitHandle.WaitOne(250) -and $c.Connected) } catch { return $false } finally { $c.Close() }
}

function Test-Url($url, $sec = 3) {
    $u = [uri]$url
    if (-not (Test-Port $u.Port)) { return $false }
    try { return ((Invoke-WebRequest $url -UseBasicParsing -TimeoutSec $sec).StatusCode -lt 500) } catch { return $false }
}

function Get-PortPid($port) {
    # Fast path first: a port nobody listens on costs one 250 ms connect, not a CIM query (Get-NetTCPConnection alone took about 3 s per call on this machine).
    if (-not (Test-Port $port)) { return $null }
    foreach ($line in (& netstat -ano -p tcp 2>$null)) {
        if ($line -match "^\s*TCP\s+\S+:$port\s+\S+\s+LISTENING\s+(\d+)\s*$" -and [int]$Matches[1] -gt 0) { return [int]$Matches[1] }      # Windows sometimes reports owner 0 for a live socket: that is not an answer
    }
    $c = $null
    try { $c = Get-NetTCPConnection -LocalPort $port -State Listen -ErrorAction Stop | Select-Object -First 1 } catch { $c = $null }
    if ($c -and $c.OwningProcess -gt 0) { return $c.OwningProcess }
    # last resort: our own servers are recognised by their command line (uvicorn on the API port, `next start -p` on the dashboard port)
    $pattern = if ($port -eq $ApiPort) { "uvicorn app\.main:app.*--port $port" } else { "next.*start.*-p\s+$port" }
    $p = Get-CimInstance Win32_Process -ErrorAction SilentlyContinue | Where-Object { $_.CommandLine -match $pattern } | Sort-Object CreationDate | Select-Object -Last 1
    if ($p) { return [int]$p.ProcessId }
    return $null
}

function Wait-For($url, $label, $maxSec) {
    $t0 = Get-Date
    while (((Get-Date) - $t0).TotalSeconds -lt $maxSec) {
        if (Test-Url $url) { return $true }
        Start-Sleep -Milliseconds 250
    }
    Say "  $label did not answer within $maxSec s. See $LogDir" "Red"
    return $false
}

function Test-Requirements {
    $ok = $true
    if (-not (Test-Path $Python)) { Say "Python environment missing (backend\.venv). Run INSTALL_AND_RUN.bat once." "Red"; $ok = $false }
    if (-not (Get-Command npm -ErrorAction SilentlyContinue)) { Say "Node.js was not found. Install the LTS version from https://nodejs.org/" "Red"; $ok = $false }
    elseif (-not (Test-Path (Join-Path $Frontend "node_modules"))) { Say "Frontend packages missing (frontend\node_modules). Run INSTALL_AND_RUN.bat once." "Red"; $ok = $false }
    return $ok
}

function Frontend-NeedsBuild {
    $stamp = Join-Path $Frontend ".next\BUILD_ID"
    if (-not (Test-Path $stamp)) { return $true }
    $built = (Get-Item $stamp).LastWriteTimeUtc
    # Only the sources are scanned: `Get-ChildItem <files> -Recurse` also walked .next and node_modules and took 32 s on every start.
    $newest = [datetime]::MinValue
    foreach ($f in [IO.Directory]::EnumerateFiles((Join-Path $Frontend "src"), "*", [IO.SearchOption]::AllDirectories)) {
        $t = [IO.File]::GetLastWriteTimeUtc($f); if ($t -gt $newest) { $newest = $t }
    }
    foreach ($name in "package.json", "next.config.mjs") {
        $f = Join-Path $Frontend $name
        if (Test-Path $f) { $t = [IO.File]::GetLastWriteTimeUtc($f); if ($t -gt $newest) { $newest = $t } }
    }
    return ($newest -gt $built)
}

function Start-Api([switch]$NoWait) {
    if (Test-Url "$ApiUrl/health") { Say "  Backend already running on $ApiUrl" "Green"; return $true }
    if (Get-PortPid $ApiPort) { Say "  Port $ApiPort is used by something that is not answering as PriceHound. Run PriceHound.bat stop, then start." "Red"; return $false }
    Say "  Starting the backend ..."
    $env:PRICEHOUND_DATA_DIR = $DataDir
    $env:PRICEHOUND_LAUNCHER = "1"
    $env:ALLOWED_ORIGINS = "$WebUrl,http://127.0.0.1:$WebPort"
    Start-Process -FilePath $Python -ArgumentList "-X", "utf8", "-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "$ApiPort" -WorkingDirectory $Backend -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDir "backend.out.log") -RedirectStandardError (Join-Path $LogDir "backend.log")
    if ($NoWait) { return $true }
    return (Wait-For "$ApiUrl/health" "Backend" 90)
}

function Start-Web([switch]$NoWait) {
    if (Test-Url $WebUrl) { Say "  Dashboard already running on $WebUrl" "Green"; return $true }
    if (Get-PortPid $WebPort) { Say "  Port $WebPort is busy but not answering. Run PriceHound.bat stop, then start." "Red"; return $false }
    $env:NEXT_PUBLIC_API_URL = "$ApiUrl/api/v1"
    $env:BACKEND_URL = $ApiUrl
    if (Frontend-NeedsBuild) {
        Say "  Building the dashboard (first start or after an update, about a minute) ..."
        $b = Start-Process -FilePath $Node -ArgumentList "`"$NextBin`"", "build" -WorkingDirectory $Frontend -WindowStyle Hidden -Wait -PassThru `
            -RedirectStandardOutput (Join-Path $LogDir "frontend-build.log") -RedirectStandardError (Join-Path $LogDir "frontend-build.err.log")
        if ($b.ExitCode -ne 0 -or -not (Test-Path (Join-Path $Frontend ".next\BUILD_ID"))) { Say "  Dashboard build failed. See $LogDir\frontend-build.log" "Red"; return $false }
    }
    Say "  Starting the dashboard ..."
    Start-Process -FilePath $Node -ArgumentList "`"$NextBin`"", "start", "-H", "127.0.0.1", "-p", "$WebPort" -WorkingDirectory $Frontend -WindowStyle Hidden `
        -RedirectStandardOutput (Join-Path $LogDir "frontend.out.log") -RedirectStandardError (Join-Path $LogDir "frontend.log")
    if ($NoWait) { return $true }
    return (Wait-For $WebUrl "Dashboard" 60)
}

function Stop-Port($port, $label) {
    $procId = Get-PortPid $port
    if ($procId) {
        & taskkill /PID $procId /T /F | Out-Null
        Say "  Stopped $label (process $procId)" "Yellow"
    } else { Say "  $label was not running" }
}

function Show-Status {
    $api = Test-Url "$ApiUrl/health"; $web = Test-Url $WebUrl
    Say ("  Backend   {0}  {1}" -f $(if ($api) { "RUNNING" } else { "stopped" }), $ApiUrl) $(if ($api) { "Green" } else { "Red" })
    Say ("  Dashboard {0}  {1}" -f $(if ($web) { "RUNNING" } else { "stopped" }), $WebUrl) $(if ($web) { "Green" } else { "Red" })
    Say "  Data      $DataDir"
    $bk = Get-ChildItem (Join-Path $DataDir "backups") -File -Filter "pricehound-db-*.sqlite" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    Say ("  Backup    {0}" -f $(if ($bk) { "$($bk.Name)  ($($bk.LastWriteTime))" } else { "none yet (the backend makes one daily)" }))
    $ext = Get-ChildItem (Join-Path $Root "extension\dist") -Filter "pricehound-extension-*.zip" -ErrorAction SilentlyContinue | Sort-Object LastWriteTime -Descending | Select-Object -First 1
    Say ("  Extension {0}" -f $(if ($ext) { $ext.FullName } else { "extension\ (load unpacked)" }))
    Say "  Logs      $LogDir"
}

function New-DesktopShortcut {
    # The shortcut runs scripts\PriceHound.vbs through wscript: no console window at any point.
    $sh = New-Object -ComObject WScript.Shell
    $places = @([Environment]::GetFolderPath("Desktop"), (Join-Path ([Environment]::GetFolderPath("Programs")) ""))
    foreach ($dir in $places) {
        $lnk = Join-Path $dir "PriceHound.lnk"
        $s = $sh.CreateShortcut($lnk)
        # Windows 11 (build 22621 and newer) runs a console program with no window at all through `conhost --headless`; VBScript (the fallback) is being switched off by default in
        # new Windows builds, and a shortcut that depends on it would stop working with no message.
        $conhost = Join-Path $env:WINDIR "System32\conhost.exe"
        if ((Test-Path $conhost) -and ([Environment]::OSVersion.Version.Build -ge 22621)) {
            $s.TargetPath = $conhost
            $s.Arguments = "--headless powershell.exe -NoProfile -ExecutionPolicy Bypass -Command `"`$env:PH_QUIET='1'; & '" + (Join-Path $PSScriptRoot "launcher.ps1") + "' start`""
        } else {
            $s.TargetPath = Join-Path $env:WINDIR "System32\wscript.exe"
            $s.Arguments = "`"" + (Join-Path $PSScriptRoot "PriceHound.vbs") + "`""
        }
        $s.WorkingDirectory = $Root
        $ico = Join-Path $Root "favicon.ico"
        if (Test-Path $ico) { $s.IconLocation = $ico }
        $s.Description = "Start PriceHound and open the dashboard"
        $s.Save()
        Say "  Shortcut created: $lnk" "Green"
    }
}

function Remove-Shortcuts {
    foreach ($dir in @([Environment]::GetFolderPath("Desktop"), [Environment]::GetFolderPath("Programs"))) {
        $lnk = Join-Path $dir "PriceHound.lnk"
        if (Test-Path $lnk) { Remove-Item $lnk -Force; Say "  Removed $lnk" "Yellow" }
    }
}

# The person's default browser, when it is Chromium-based (Chrome, Edge, Brave, Vivaldi, Opera): the PriceHound extension runs there, and so does price verification.
# Anything else (Firefox, Safari-like, unknown) falls back to Edge, then Chrome.
function Get-BrowserExe {
    $chromium = "msedge|chrome|brave|vivaldi|opera|chromium"
    try {
        $prog = (Get-ItemProperty "HKCU:\Software\Microsoft\Windows\Shell\Associations\UrlAssociations\https\UserChoice" -ErrorAction Stop).ProgId
        $cmd = (Get-ItemProperty "Registry::HKEY_CLASSES_ROOT\$prog\shell\open\command" -ErrorAction Stop)."(default)"
        if ($cmd -match '"([^"]+\.exe)"') {
            $exe = $Matches[1]
            if ((Test-Path $exe) -and ([IO.Path]::GetFileNameWithoutExtension($exe) -match $chromium)) { return $exe }
        }
    } catch { }
    $cands = @("${env:ProgramFiles(x86)}\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Microsoft\Edge\Application\msedge.exe", "$env:ProgramFiles\Google\Chrome\Application\chrome.exe", "${env:ProgramFiles(x86)}\Google\Chrome\Application\chrome.exe", "$env:LOCALAPPDATA\Google\Chrome\Application\chrome.exe")
    return ($cands | Where-Object { Test-Path $_ } | Select-Object -First 1)
}

function Get-OpenMode {
    try { $m = (Get-Content (Join-Path $DataDir "app_runtime.json") -Raw | ConvertFrom-Json).open_mode; if ($m -in "app", "tab") { return $m } } catch { }
    return "app"
}

# Opens the dashboard as an app window or a tab (Settings -> Run in the background), in a Chromium browser so the extension and price verification work there.
function Open-App([string]$Target = "") {
    if ($env:PH_NO_OPEN -eq "1") { return }
    if (-not $Target) { $Target = $WebUrl }
    $exe = Get-BrowserExe
    if (-not $exe) { Start-Process $Target; return }
    if ((Get-OpenMode) -eq "app") { Start-Process $exe -ArgumentList ("--app=`"$target`"") } else { Start-Process $exe -ArgumentList ("`"$target`"") }
}

function Show-Failure($text) {
    if ($env:PH_QUIET -eq "1") {
        Add-Type -AssemblyName System.Windows.Forms
        [void][System.Windows.Forms.MessageBox]::Show($text + "`n`nLogs: $LogDir", "PriceHound", "OK", "Error")
    }
}

Say ""
Say "  PriceHound" "Cyan"
switch ($Action.ToLower()) {
    "stop"     { Stop-Port $WebPort "Dashboard"; Stop-Port $ApiPort "Backend" }
    "status"   { Show-Status }
    "shortcut" { New-DesktopShortcut }
    "unshortcut" { Remove-Shortcuts }
    "open"     { Open-App }
    { $_ -in "start", "restart" } {
        if ($_ -eq "restart") { Stop-Port $WebPort "Dashboard"; Stop-Port $ApiPort "Backend"; Start-Sleep 2 }
        if (-not (Test-Requirements)) { Show-Failure "PriceHound is not set up yet. Run INSTALL_AND_RUN.bat once."; exit 1 }
        $alreadyUp = (Test-Url "$ApiUrl/health") -and (Test-Url $WebUrl)
        $a = Start-Api -NoWait
        # The window opens at once on a small "starting" page that jumps to the dashboard when both servers answer (a cold start is python imports, about 10-20 s, and after an update
        # the dashboard is rebuilt first: the page must not wait for either).
        if ($a) {
            if ($alreadyUp) { Open-App } else { Open-App ("file:///" + ((Join-Path $PSScriptRoot "starting.html") -replace "\\", "/")) }
        }
        $secWindow = [math]::Round(((Get-Date) - $script:T0).TotalSeconds, 1)
        $w = Start-Web -NoWait
        $a = $a -and (Wait-For "$ApiUrl/health" "Backend" 90)
        $secApi = [math]::Round(((Get-Date) - $script:T0).TotalSeconds, 1)
        $w = $w -and (Wait-For $WebUrl "Dashboard" 60)
        if ($a -and $w) {
            $secReady = [math]::Round(((Get-Date) - $script:T0).TotalSeconds, 1)
            # Written every start (a few bytes): when the window was requested, when the backend and the dashboard answered. The owner's real cold-start numbers accumulate here.
            try { (@{ at = (Get-Date -Format "s"); already_running = $alreadyUp; window_requested_s = $secWindow; backend_ready_s = $secApi; both_ready_s = $secReady } | ConvertTo-Json -Compress) | Add-Content -Path (Join-Path $LogDir "startup_timing.jsonl") } catch { }
            Say "`n  Ready." "Green"; exit 0
        }
        Show-Status
        Say "`n  PriceHound did not start completely. The messages above say why." "Red"
        Show-Failure "PriceHound did not start completely."
        exit 1
    }
    default    { Say "  Unknown action '$Action'. Use: start, stop, restart, status, open, shortcut, unshortcut" "Red"; exit 2 }
}

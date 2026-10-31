# Waits for the 2,000-store crawl (scheduled task PriceHoundRun2000) to finish, then runs scripts\post_crawl_report.py --retry once:
# coverage tally (clean and priced), the stores that failed only on network errors, ONE careful headless concurrency-1 re-measurement of exactly those stores,
# the offline accuracy sample, and docs\coverage\POST_CRAWL_REPORT_<date>.md. Log: backend\post_crawl.log. It never touches the running crawl.
# Stop it any time with:  Stop-ScheduledTask PriceHoundPostCrawl ; Unregister-ScheduledTask PriceHoundPostCrawl -Confirm:$false
$backend = Split-Path -Parent $PSScriptRoot
Set-Location $backend
$log = Join-Path $backend "post_crawl.log"
$jsonl = Join-Path $backend "coverage_2000.jsonl"
"$(Get-Date -Format s) waiting for PriceHoundRun2000 to finish" | Out-File -FilePath $log -Append -Encoding utf8
while ($true) {
    $running = (Get-ScheduledTask -TaskName "PriceHoundRun2000" -ErrorAction SilentlyContinue).State -eq "Running"
    $rows = if (Test-Path $jsonl) { (Get-Content $jsonl | Measure-Object -Line).Lines } else { 0 }
    $idleMin = if (Test-Path $jsonl) { ((Get-Date) - (Get-Item $jsonl).LastWriteTime).TotalMinutes } else { 999 }
    if (-not $running -and ($rows -ge 1900 -or $idleMin -ge 20)) { break }
    Start-Sleep -Seconds 300
}
Start-Sleep -Seconds 60
"$(Get-Date -Format s) crawl finished ($rows stores); running the post-crawl report" | Out-File -FilePath $log -Append -Encoding utf8
& (Join-Path $backend ".venv\Scripts\python.exe") (Join-Path $backend "scripts\post_crawl_report.py") --retry *>> $log
"$(Get-Date -Format s) post-crawl report done" | Out-File -FilePath $log -Append -Encoding utf8

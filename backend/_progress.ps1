# progress of the overnight run (read-only). Note: PowerShell variables are case-insensitive: never name two variables $w and $W.
$ok = 'STRUCTURED_OK','VERIFIED_FEED','DOM_CORROBORATED','ID_VERIFIED','DOM_ONLY','OUT_OF_STOCK'
$total = 0; $working = 0
foreach ($p in 1,2,3) {
  $f = Join-Path $PSScriptRoot "overnight_phase$p.jsonl"
  if (Test-Path $f) {
    $rows = Get-Content $f | ForEach-Object { $_ | ConvertFrom-Json }
    $n = @($rows | Where-Object { $ok -contains $_.outcome }).Count
    $total += $rows.Count; $working += $n
    "phase $p : done $($rows.Count)   working $n   failed $($rows.Count - $n)"
  }
}
"ALL: $total / 850 measured, $working working (raw, before the audit)"
Get-Date
Get-Content (Join-Path $PSScriptRoot "overnight_run.log") | Select-Object -Last 3

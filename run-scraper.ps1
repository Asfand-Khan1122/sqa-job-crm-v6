# run-scraper.ps1 - Runs scraper and shows Windows Toast/Balloon notification
$output = python scraper.py 2>&1 | Out-String
Write-Host $output -ForegroundColor Cyan

$summary = ($output -split "`n" | Where-Object { $_ -match "Done!" } | Select-Object -Last 1).Trim()
if (-not $summary) { $summary = "Scraper finished. Check terminal for details." }

Add-Type -AssemblyName System.Windows.Forms
$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.BalloonTipTitle = "SQA Job CRM - Scraper Complete"
$notify.BalloonTipText = $summary
$notify.Visible = $true
$notify.ShowBalloonTip(6000)
Start-Sleep -Seconds 6
$notify.Dispose()

# run-all.ps1 - Runs LinkedIn Feed + Portal scrapers and shows Windows Notification
Write-Host "Running LinkedIn Feed Scraper (All Lahore + Remote SQA keywords)..." -ForegroundColor Yellow
$outFeed = python linkedin_feed_scraper.py 2>&1 | Out-String
Write-Host $outFeed -ForegroundColor Cyan

Write-Host "Running Portal Scraper (LinkedIn Jobs / RemoteOK / Remotive / Arbeitnow)..." -ForegroundColor Yellow
$outPortal = python scraper.py 2>&1 | Out-String
Write-Host $outPortal -ForegroundColor Cyan

$feedLine = ($outFeed -split "`n" | Where-Object { $_ -match "Done!" } | Select-Object -Last 1).Trim()
$portalLine = ($outPortal -split "`n" | Where-Object { $_ -match "Done!" } | Select-Object -Last 1).Trim()
if (-not $feedLine) { $feedLine = "Feed scraper finished." }
if (-not $portalLine) { $portalLine = "Portal scraper finished." }

$msg = "$feedLine`n$portalLine"

Add-Type -AssemblyName System.Windows.Forms
$notify = New-Object System.Windows.Forms.NotifyIcon
$notify.Icon = [System.Drawing.SystemIcons]::Information
$notify.BalloonTipTitle = "SQA Job CRM - New Leads Updated"
$notify.BalloonTipText = $msg
$notify.Visible = $true
$notify.ShowBalloonTip(8000)
Start-Sleep -Seconds 8
$notify.Dispose()

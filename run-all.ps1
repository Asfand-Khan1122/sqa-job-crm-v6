Set-Location "D:\scraber folder\sqa-job-crm-v7"

Write-Host "=== 1. Running LinkedIn Feed Scraper ===" -ForegroundColor Yellow
$outFeed = python linkedin_feed_scraper.py 2>&1 | Out-String
Write-Host $outFeed -ForegroundColor Cyan

Write-Host "=== 2. Running Portal Scraper ===" -ForegroundColor Yellow
$outPortal = python scraper.py 2>&1 | Out-String
Write-Host $outPortal -ForegroundColor Cyan

$feedLine = ($outFeed -split "`n" | Where-Object { $_ -match "Done!" } | Select-Object -Last 1).Trim()
$portalLine = ($outPortal -split "`n" | Where-Object { $_ -match "Done!" } | Select-Object -Last 1).Trim()
$summary = "$feedLine`n$portalLine"

Write-Host "`n=== RUN SUMMARY ===" -ForegroundColor Green
Write-Host $summary

try {
    [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType = WindowsRuntime] | Out-Null
    $template = [Windows.UI.Notifications.ToastNotificationManager]::GetTemplateContent([Windows.UI.Notifications.ToastTemplateType]::ToastText02)
    $textNodes = $template.GetElementsByTagName("text")
    $textNodes.Item(0).AppendChild($template.CreateTextNode("SQA Job CRM - Leads Updated")) | Out-Null
    $textNodes.Item(1).AppendChild($template.CreateTextNode($summary)) | Out-Null
    $toast = [Windows.UI.Notifications.ToastNotification]::new($template)
    [Windows.UI.Notifications.ToastNotificationManager]::CreateToastNotifier("SQA Job CRM").Show($toast)
} catch {
    Add-Type -AssemblyName PresentationFramework
    [System.Windows.MessageBox]::Show($summary, "SQA Job CRM - Run Complete") | Out-Null
}

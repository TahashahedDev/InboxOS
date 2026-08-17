# InboxOS — Stop dev services (Windows PowerShell)
param()

Write-Host "[dev] Stopping InboxOS services..." -ForegroundColor Yellow

$BackendPidFile = "$env:TEMP\inboxos-backend.pid"
$FrontendPidFile = "$env:TEMP\inboxos-frontend.pid"

foreach ($file in @($BackendPidFile, $FrontendPidFile)) {
  if (Test-Path $file) {
    $id = Get-Content $file
    Stop-Job -Id $id -ErrorAction SilentlyContinue
    Remove-Item $file -ErrorAction SilentlyContinue
  }
}

# Kill remaining processes on dev ports
foreach ($port in @(8000, 3000)) {
  $conn = Get-NetTCPConnection -LocalPort $port -ErrorAction SilentlyContinue
  if ($conn) {
    $conn | ForEach-Object { Stop-Process -Id $_.OwningProcess -Force -ErrorAction SilentlyContinue }
    Write-Host "[dev] Killed process on :$port" -ForegroundColor Yellow
  }
}

Write-Host "[dev] Done." -ForegroundColor Green

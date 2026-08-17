# InboxOS — Start both services (Windows PowerShell)
param()

$Root = Split-Path -Parent $PSScriptRoot
$BackendPidFile = "$env:TEMP\inboxos-backend.pid"
$FrontendPidFile = "$env:TEMP\inboxos-frontend.pid"

function Test-Port {
  param([int]$Port)
  $conn = Get-NetTCPConnection -LocalPort $Port -ErrorAction SilentlyContinue
  return $null -ne $conn
}

if (Test-Port 8000) {
  Write-Host "[dev] WARNING: Port 8000 already in use." -ForegroundColor Yellow
}
if (Test-Port 3000) {
  Write-Host "[dev] WARNING: Port 3000 already in use." -ForegroundColor Yellow
}

if (-not (Test-Path "$Root\backend\.venv\Scripts\uvicorn.exe")) {
  Write-Host "[dev] ERROR: backend\.venv not found. Run: npm run setup" -ForegroundColor Red
  exit 1
}

Write-Host "[dev] Starting InboxOS..." -ForegroundColor Cyan
Write-Host "[dev] Backend -> http://localhost:8000" -ForegroundColor Cyan
Write-Host "[dev] Frontend -> http://localhost:3000" -ForegroundColor Green
Write-Host "[dev] Press Ctrl+C to stop.`n" -ForegroundColor Yellow

$backendJob = Start-Job -ScriptBlock {
  param($root)
  Set-Location "$root\backend"
  & ".\.venv\Scripts\uvicorn.exe" app.main:app --reload --port 8000 2>&1 | ForEach-Object { "[backend] $_" }
} -ArgumentList $Root

$frontendJob = Start-Job -ScriptBlock {
  param($root)
  Set-Location "$root\frontend"
  npm run dev 2>&1 | ForEach-Object { "[frontend] $_" }
} -ArgumentList $Root

$backendJob.Id | Out-File $BackendPidFile
$frontendJob.Id | Out-File $FrontendPidFile

try {
  while ($true) {
    Receive-Job -Job $backendJob | Write-Host -ForegroundColor Cyan
    Receive-Job -Job $frontendJob | Write-Host -ForegroundColor Green
    Start-Sleep -Milliseconds 200
  }
} finally {
  Stop-Job -Job $backendJob, $frontendJob
  Remove-Job -Job $backendJob, $frontendJob
  Remove-Item $BackendPidFile, $FrontendPidFile -ErrorAction SilentlyContinue
  Write-Host "[dev] Stopped." -ForegroundColor Yellow
}

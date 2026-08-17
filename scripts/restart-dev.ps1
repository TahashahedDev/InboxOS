# InboxOS — Restart dev services (Windows PowerShell)
param()

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
& "$ScriptDir\stop-dev.ps1"
Start-Sleep -Seconds 1
& "$ScriptDir\start-dev.ps1"

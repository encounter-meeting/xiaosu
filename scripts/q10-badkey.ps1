# Q10 error-fallback drill (English-only output to avoid PS 5.1 encoding issues).
#   start : switch IM Worker to an invalid LLM key (does NOT touch .env)
#   stop  : restore the real key
# Usage:
#   powershell -ExecutionPolicy Bypass -File .\scripts\q10-badkey.ps1 start
#   powershell -ExecutionPolicy Bypass -File .\scripts\q10-badkey.ps1 stop
param(
    [ValidateSet("start", "stop")]
    [string]$Action = "start"
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
Set-Location $RootDir

if ($Action -eq "start") {
    docker compose -f docker-compose.yml -f docker-compose.q10.yml up -d --no-deps im-worker
    Write-Host "[Q10] IM Worker now uses an INVALID LLM key."
    Write-Host "[Q10] Send any message in DingTalk: it should reply 'service temporarily unavailable' quickly."
    Write-Host "[Q10] Restore with: powershell -ExecutionPolicy Bypass -File .\scripts\q10-badkey.ps1 stop"
}
else {
    docker compose up -d --no-deps im-worker
    Write-Host "[Q10] Real key restored, IM Worker recreated."
}

# 故障演练（Windows PowerShell 版）：把 IM Worker 的 LLM Key 临时替换为无效值（不改 .env）
# 用法：
#   powershell -ExecutionPolicy Bypass -File .\scripts\fault-drill.ps1 start
#   powershell -ExecutionPolicy Bypass -File .\scripts\fault-drill.ps1 stop
param(
    [ValidateSet("start", "stop")]
    [string]$Action = "start"
)

$ErrorActionPreference = "Stop"
$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
Set-Location $RootDir

if ($Action -eq "start") {
    docker compose -f docker-compose.yml -f docker-compose.fault-drill.yml up -d --no-deps im-worker
    Write-Host "[drill] IM Worker now uses an INVALID LLM key."
    Write-Host "[drill] Send any message: it should reply 'service temporarily unavailable' quickly."
    Write-Host "[drill] Restore with: powershell -File .\scripts\fault-drill.ps1 stop"
}
else {
    docker compose up -d --no-deps im-worker
    Write-Host "[drill] Real key restored, IM Worker recreated."
}

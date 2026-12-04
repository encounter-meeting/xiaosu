# 一键启动完整服务（Windows PowerShell 版）：Chroma + FastAPI + IM Worker + Next.js
# 用法：powershell -ExecutionPolicy Bypass -File .\scripts\start.ps1
$ErrorActionPreference = "Stop"

$ScriptDir = Split-Path -Parent $MyInvocation.MyCommand.Path
$RootDir = Split-Path -Parent $ScriptDir
Set-Location $RootDir

if (-not (Test-Path ".env")) {
    Write-Host "错误：缺少 .env 文件。请先执行：Copy-Item .env.example .env，并填写 API Key / 钉钉凭据。" -ForegroundColor Red
    exit 1
}

Write-Host "==> [小苏] 构建并启动全套服务（首次约 2-4 分钟）..."
docker compose up -d --build

Write-Host "==> 等待后端就绪（http://localhost:8000/health）..."
$ready = $false
for ($i = 0; $i -lt 60; $i++) {
    try {
        $null = Invoke-WebRequest -Uri "http://localhost:8000/health" -TimeoutSec 3 -UseBasicParsing
        $ready = $true
        break
    }
    catch { Start-Sleep -Seconds 2 }
}
if (-not $ready) {
    Write-Host "错误：后端 120 秒内未就绪，请执行 docker compose logs backend 排查。" -ForegroundColor Red
    exit 1
}
Write-Host "    后端已就绪"

$documents = Invoke-RestMethod -Uri "http://localhost:8000/api/documents" -TimeoutSec 10
if ($documents.documents.Count -eq 0) {
    Write-Host "==> 知识库为空，请先执行 bash ./scripts/seed.sh 导入示例文档（或在后台手动上传）"
}

Write-Host ""
Write-Host "==> [小苏] 启动完成" -ForegroundColor Green
Write-Host "    管理后台:  http://localhost:3000"
Write-Host "    API 文档:  http://localhost:8000/docs"
Write-Host "    Chroma:    http://localhost:8001"
Write-Host "    IM Worker: 已随 compose 启动（钉钉 Stream 长连接）"
Write-Host "    停止服务:  docker compose down"

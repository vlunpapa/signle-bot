# 启动信号Bot
# 使用方法: .\scripts\start_bot.ps1

$scriptPath = Split-Path -Parent $MyInvocation.MyCommand.Path
$projectRoot = Split-Path -Parent $scriptPath

Set-Location $projectRoot

Write-Host "=" * 60
Write-Host "启动信号Bot"
Write-Host "=" * 60
Write-Host ""

# 检查虚拟环境
if (-not (Test-Path "venv\Scripts\python.exe")) {
    Write-Host "❌ 虚拟环境不存在，请先创建虚拟环境"
    exit 1
}

# 检查配置文件
if (-not (Test-Path ".env")) {
    Write-Host "❌ .env文件不存在，请先配置"
    exit 1
}

Write-Host "正在启动信号Bot..."
Write-Host ""

# 设置环境变量（如果.env文件中没有配置）
if (-not $env:HELIUS_API_KEY) {
    $env:HELIUS_API_KEY = "a683c6ef-6696-4f24-9355-9b1db44eb4c0"
    Write-Host "已设置HELIUS_API_KEY环境变量" -ForegroundColor Green
}

# 设置Python编码
$env:PYTHONIOENCODING = "utf-8"

# 启动Bot
.\venv\Scripts\python.exe main.py


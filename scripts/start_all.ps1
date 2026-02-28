# 启动所有Bot服务（用于测试，非生产环境）
# 生产环境建议使用Windows服务或Docker

param(
    [switch]$Background
)

$ProjectPath = Split-Path -Parent $PSScriptRoot
$Env:HELIUS_API_KEY = "a683c6ef-6696-4f24-9355-9b1db44eb4c0"
$Env:PYTHONIOENCODING = "utf-8"

Write-Host "=== 启动所有Bot服务 ===" -ForegroundColor Cyan

# 检查虚拟环境
$VenvPath = Join-Path $ProjectPath "venv\Scripts\Activate.ps1"
if (Test-Path $VenvPath) {
    Write-Host "✅ 检测到虚拟环境" -ForegroundColor Green
    & $VenvPath
} else {
    Write-Host "⚠️  未检测到虚拟环境，使用系统Python" -ForegroundColor Yellow
}

# 切换到项目目录
Set-Location $ProjectPath

# 启动主Bot
Write-Host "`n🚀 启动主信号Bot..." -ForegroundColor Yellow
if ($Background) {
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "cd '$ProjectPath'; `$env:HELIUS_API_KEY='a683c6ef-6696-4f24-9355-9b1db44eb4c0'; `$env:PYTHONIOENCODING='utf-8'; if (Test-Path 'venv\Scripts\Activate.ps1') { .\venv\Scripts\Activate.ps1; python main.py } else { python main.py }"
    )
} else {
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "cd '$ProjectPath'; `$env:HELIUS_API_KEY='a683c6ef-6696-4f24-9355-9b1db44eb4c0'; `$env:PYTHONIOENCODING='utf-8'; if (Test-Path 'venv\Scripts\Activate.ps1') { .\venv\Scripts\Activate.ps1; python main.py } else { python main.py }"
    )
}

# 等待一下
Start-Sleep -Seconds 3

# 启动中继服务
Write-Host "🚀 启动消息中继服务..." -ForegroundColor Yellow
if ($Background) {
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "cd '$ProjectPath'; `$env:PYTHONIOENCODING='utf-8'; if (Test-Path 'venv\Scripts\Activate.ps1') { .\venv\Scripts\Activate.ps1; python relay_main.py } else { python relay_main.py }"
    )
} else {
    Start-Process powershell -ArgumentList @(
        "-NoExit",
        "-Command",
        "cd '$ProjectPath'; `$env:PYTHONIOENCODING='utf-8'; if (Test-Path 'venv\Scripts\Activate.ps1') { .\venv\Scripts\Activate.ps1; python relay_main.py } else { python relay_main.py }"
    )
}

Write-Host "`n✅ 所有服务已启动" -ForegroundColor Green
Write-Host "查看日志: logs\bot.log 和 logs\relay.log" -ForegroundColor Yellow

# Windows服务安装脚本
# 用于将Bot安装为Windows服务，实现24小时运行

param(
    [switch]$Install,
    [switch]$Uninstall,
    [switch]$Start,
    [switch]$Stop,
    [switch]$Restart,
    [switch]$Status
)

$ServiceNameBot = "TelegramSignalBot"
$ServiceNameRelay = "TelegramSignalRelay"
$ProjectPath = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$PythonPath = Join-Path $ProjectPath "venv\Scripts\python.exe"
$BotScript = Join-Path $ProjectPath "main.py"
$RelayScript = Join-Path $ProjectPath "relay_main.py"
$WorkingDirectory = $ProjectPath

# 检查NSSM是否安装（用于创建Windows服务）
$NSSMPath = Join-Path $ProjectPath "scripts\nssm.exe"
if (-not (Test-Path $NSSMPath)) {
    Write-Host "❌ NSSM未找到，正在下载..." -ForegroundColor Red
    $NSSMUrl = "https://nssm.cc/release/nssm-2.24.zip"
    $NSSMZip = Join-Path $ProjectPath "scripts\nssm.zip"
    Invoke-WebRequest -Uri $NSSMUrl -OutFile $NSSMZip
    Expand-Archive -Path $NSSMZip -DestinationPath (Join-Path $ProjectPath "scripts") -Force
    Remove-Item $NSSMZip -Force
    
    # 找到nssm.exe（可能在win32或win64目录下）
    $NSSMExe = Get-ChildItem -Path (Join-Path $ProjectPath "scripts") -Filter "nssm.exe" -Recurse | Select-Object -First 1
    if ($NSSMExe) {
        Copy-Item $NSSMExe.FullName $NSSMPath -Force
        Write-Host "✅ NSSM已下载并复制" -ForegroundColor Green
    }
}

# 设置环境变量
$EnvVars = @{
    "HELIUS_API_KEY" = $env:HELIUS_API_KEY
    "PYTHONIOENCODING" = "utf-8"
}

function Install-Service {
    param($ServiceName, $PythonPath, $ScriptPath, $WorkingDir, $Description)
    
    Write-Host "正在安装服务: $ServiceName" -ForegroundColor Yellow
    
    # 卸载已存在的服务
    & $NSSMPath stop $ServiceName 2>$null
    & $NSSMPath remove $ServiceName confirm 2>$null
    
    # 创建新服务
    & $NSSMPath install $ServiceName $PythonPath $ScriptPath
    
    # 设置工作目录
    & $NSSMPath set $ServiceName AppDirectory $WorkingDir
    
    # 设置描述
    & $NSSMPath set $ServiceName Description $Description
    
    # 设置环境变量
    foreach ($key in $EnvVars.Keys) {
        if ($EnvVars[$key]) {
            & $NSSMPath set $ServiceName AppEnvironmentExtra "$key=$($EnvVars[$key])"
        }
    }
    
    # 设置日志目录
    $LogPath = Join-Path $WorkingDir "logs"
    & $NSSMPath set $ServiceName AppStdout (Join-Path $LogPath "$ServiceName-stdout.log")
    & $NSSMPath set $ServiceName AppStderr (Join-Path $LogPath "$ServiceName-stderr.log")
    
    # 设置自动启动
    & $NSSMPath set $ServiceName Start SERVICE_AUTO_START
    
    # 设置故障恢复
    & $NSSMPath set $ServiceName AppRestartDelay 5000
    & $NSSMPath set $ServiceName AppExit Default Restart
    
    Write-Host "✅ 服务已安装: $ServiceName" -ForegroundColor Green
}

function Uninstall-Service {
    param($ServiceName)
    
    Write-Host "正在卸载服务: $ServiceName" -ForegroundColor Yellow
    & $NSSMPath stop $ServiceName
    & $NSSMPath remove $ServiceName confirm
    Write-Host "✅ 服务已卸载: $ServiceName" -ForegroundColor Green
}

function Start-Service {
    param($ServiceName)
    & $NSSMPath start $ServiceName
    Write-Host "✅ 服务已启动: $ServiceName" -ForegroundColor Green
}

function Stop-Service {
    param($ServiceName)
    & $NSSMPath stop $ServiceName
    Write-Host "✅ 服务已停止: $ServiceName" -ForegroundColor Green
}

function Get-ServiceStatus {
    param($ServiceName)
    $status = Get-Service -Name $ServiceName -ErrorAction SilentlyContinue
    if ($status) {
        Write-Host "$ServiceName 状态: $($status.Status)" -ForegroundColor $(if ($status.Status -eq 'Running') { 'Green' } else { 'Yellow' })
    } else {
        Write-Host "$ServiceName 未安装" -ForegroundColor Red
    }
}

# 主逻辑
if ($Install) {
    Write-Host "=== 安装Windows服务 ===" -ForegroundColor Cyan
    
    if (-not (Test-Path $NSSMPath)) {
        Write-Host "❌ NSSM未找到，请先运行脚本下载" -ForegroundColor Red
        exit 1
    }
    
    if (-not (Test-Path $PythonPath)) {
        Write-Host "❌ Python环境未找到: $PythonPath" -ForegroundColor Red
        exit 1
    }
    
    # 安装Bot服务
    Install-Service -ServiceName $ServiceNameBot -PythonPath $PythonPath -ScriptPath $BotScript -WorkingDir $WorkingDirectory -Description "Telegram Signal Bot - 24/7运行"
    
    # 安装Relay服务
    Install-Service -ServiceName $ServiceNameRelay -PythonPath $PythonPath -ScriptPath $RelayScript -WorkingDir $WorkingDirectory -Description "Telegram Signal Relay - 24/7运行"
    
    Write-Host "`n✅ 所有服务已安装完成！" -ForegroundColor Green
    Write-Host "使用以下命令管理服务：" -ForegroundColor Yellow
    Write-Host "  启动: .\install_windows_service.ps1 -Start" -ForegroundColor White
    Write-Host "  停止: .\install_windows_service.ps1 -Stop" -ForegroundColor White
    Write-Host "  状态: .\install_windows_service.ps1 -Status" -ForegroundColor White
    
} elseif ($Uninstall) {
    Write-Host "=== 卸载Windows服务 ===" -ForegroundColor Cyan
    Uninstall-Service -ServiceName $ServiceNameBot
    Uninstall-Service -ServiceName $ServiceNameRelay
    Write-Host "✅ 所有服务已卸载" -ForegroundColor Green
    
} elseif ($Start) {
    Write-Host "=== 启动服务 ===" -ForegroundColor Cyan
    Start-Service -ServiceName $ServiceNameBot
    Start-Service -ServiceName $ServiceNameRelay
    
} elseif ($Stop) {
    Write-Host "=== 停止服务 ===" -ForegroundColor Cyan
    Stop-Service -ServiceName $ServiceNameBot
    Stop-Service -ServiceName $ServiceNameRelay
    
} elseif ($Restart) {
    Write-Host "=== 重启服务 ===" -ForegroundColor Cyan
    Stop-Service -ServiceName $ServiceNameBot
    Stop-Service -ServiceName $ServiceNameRelay
    Start-Sleep -Seconds 3
    Start-Service -ServiceName $ServiceNameBot
    Start-Service -ServiceName $ServiceNameRelay
    
} elseif ($Status) {
    Write-Host "=== 服务状态 ===" -ForegroundColor Cyan
    Get-ServiceStatus -ServiceName $ServiceNameBot
    Get-ServiceStatus -ServiceName $ServiceNameRelay
    
} else {
    Write-Host @"
Windows服务管理脚本

用法:
  .\install_windows_service.ps1 -Install    # 安装服务
  .\install_windows_service.ps1 -Uninstall  # 卸载服务
  .\install_windows_service.ps1 -Start      # 启动服务
  .\install_windows_service.ps1 -Stop       # 停止服务
  .\install_windows_service.ps1 -Restart    # 重启服务
  .\install_windows_service.ps1 -Status     # 查看状态

注意:
  - 需要管理员权限运行
  - 首次运行会自动下载NSSM工具
  - 确保已配置环境变量（HELIUS_API_KEY等）
"@ -ForegroundColor Yellow
}

@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo.
echo  [1] 启动控制面板
echo  [2] 启动配置向导（换群组/账号/设备时使用）
echo.
set /p choice=请选择 (1/2，直接回车=1): 
if "%choice%"=="" set choice=1
if "%choice%"=="2" (
    echo.
    echo  正在启动配置向导...
    if exist venv\Scripts\python.exe (
        venv\Scripts\python.exe config_panel.py
    ) else (
        python config_panel.py
    )
    echo.
    echo  配置向导已关闭。
) else (
    echo.
    echo  正在启动控制面板...
    if exist venv\Scripts\python.exe (
        venv\Scripts\python.exe control_panel.py
    ) else (
        python control_panel.py
    )
    echo.
    echo  控制面板已关闭。
)
echo.
echo  按任意键退出...
pause >nul

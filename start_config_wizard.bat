@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 启动配置向导...
if exist venv\Scripts\python.exe (
    venv\Scripts\python.exe config_panel.py
) else (
    python config_panel.py
)
pause

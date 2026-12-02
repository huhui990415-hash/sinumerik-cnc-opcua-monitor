@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo ================================================
echo   SINUMERIK OPC UA 机床数据采集与监控
echo ================================================
echo.

if not exist ".venv\Scripts\python.exe" (
    echo [错误] 未找到虚拟环境，请先运行以下命令安装依赖：
    echo   python -m venv .venv
    echo   .venv\Scripts\pip install -r requirements.txt
    echo.
    pause
    exit /b 1
)

echo 正在启动采集服务...
echo 启动后请在浏览器打开: http://127.0.0.1:8000
echo 按 Ctrl+C 停止服务
echo.

start "" http://127.0.0.1:8000
".venv\Scripts\python.exe" -m uvicorn backend.main:app --host 127.0.0.1 --port 8000
pause

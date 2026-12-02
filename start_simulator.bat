@echo off
chcp 65001 >nul
cd /d "%~dp0"
echo 正在启动 SINUMERIK OPC UA 模拟服务器 (端口 4841)...
echo 该服务器用于测试，无需真实机床或 SINUTRAIN。
echo.
".venv\Scripts\python.exe" -u simulator/sinumerik_sim.py --port 4841
pause

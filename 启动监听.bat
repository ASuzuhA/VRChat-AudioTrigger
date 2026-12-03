@echo off
cd /d "%~dp0"
title VRChat 钓鱼 · 声音触发器
call "%~dp0_deps.bat"
if errorlevel 1 (
  pause
  exit /b 1
)
"%PYEXE%" audiotrigger.py %*
echo.
echo 程序已退出。
pause
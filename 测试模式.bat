@echo off
cd /d "%~dp0"
title 测试模式（只显示命中，不点击）
call "%~dp0_deps.bat"
if errorlevel 1 (
  pause
  exit /b 1
)
"%PYEXE%" audiotrigger.py --test %*
echo.
pause
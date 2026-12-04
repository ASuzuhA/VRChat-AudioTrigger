@echo off
cd /d "%~dp0"
title AudioTrigger - 管理员
echo 正在以管理员权限启动（弹 UAC 请点"是"）...
powershell -NoProfile -ExecutionPolicy Bypass -Command "Start-Process -FilePath '%~dp0AudioTrigger.exe' -WorkingDirectory '%~dp0' -Verb RunAs"
if errorlevel 1 (
  echo 启动失败，请右键 AudioTrigger.exe - 以管理员身份运行。
  pause
)
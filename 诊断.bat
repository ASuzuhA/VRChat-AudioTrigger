@echo off
cd /d "%~dp0"
title ÉùÒô´¥·¢Æ÷ ¡¤ Õï¶Ï
call "%~dp0_deps.bat"
if errorlevel 1 (
  pause
  exit /b 1
)
"%PYEXE%" doctor.py %*
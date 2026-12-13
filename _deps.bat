@echo off
rem Source launches only. Return the interpreter path and language to _launch.bat.
set "PYEXE="
where python >nul 2>&1 && set "PYEXE=python"
for %%V in (311 312 313 314 315) do if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python%%V\python.exe"

if not defined PYEXE exit /b 2

"%PYEXE%" -S -c "import i18n; raise SystemExit(42 if i18n.IS_CHINESE else 0)" 2>nul
rem The Windows Store alias can appear in PATH even without a Python installation.
if "%ERRORLEVEL%"=="9009" exit /b 2
if "%ERRORLEVEL%"=="42" set "AT_LANG=zh"
if exist "lib\numpy" if exist "lib\pyaudiowpatch" (
  if exist "lib\capture_system_or_process_audio" exit /b 0
  rem Python before 3.11 or 32-bit Python supports device loopback only.
  "%PYEXE%" -c "import sys; sys.exit(0 if sys.version_info < (3, 11) or sys.maxsize <= 2**32 else 1)"
  if not errorlevel 1 exit /b 0
)

if "%AT_LANG%"=="zh" (echo 正在安装缺少的依赖，需要联网...) else (echo Installing missing dependencies. Internet access is required...)
"%PYEXE%" -m pip install --disable-pip-version-check --no-input --target lib -r requirements.txt
if errorlevel 1 (
  if "%AT_LANG%"=="zh" (echo [错误] 依赖安装失败。请检查网络后重试，或手动运行以下命令。) else (echo [Error] Installation failed. Check your connection or run this command manually.)
  echo "%PYEXE%" -m pip install --target lib -r requirements.txt
  exit /b 1
)
if not exist "lib\pyaudiowpatch" (
  if "%AT_LANG%"=="zh" (echo [错误] 在 lib 中找不到 pyaudiowpatch，请检查安装结果。) else (echo [Error] pyaudiowpatch is missing from lib. Check the installation.)
  exit /b 1
)
if "%AT_LANG%"=="zh" (echo 依赖安装完成。) else (echo Dependencies installed.)
exit /b 0

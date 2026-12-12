@echo off
rem === 被其他 bat 调用：检查 Python 和依赖 ===
set "PYEXE="
where python >nul 2>&1 && set "PYEXE=python"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python311\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python311\python.exe"
if not defined PYEXE if exist "%LOCALAPPDATA%\Programs\Python\Python312\python.exe" set "PYEXE=%LOCALAPPDATA%\Programs\Python\Python312\python.exe"

if not defined PYEXE (
  echo.
  echo [错误] 没有检测到 Python。
  echo 请先安装 64 位 Python 3.11 或更高版本，安装时务必勾选 "Add python.exe to PATH"
  echo 下载地址: https://www.python.org/downloads/
  echo.
  exit /b 1
)

if exist "lib\numpy" if exist "lib\pyaudiowpatch" (
  if exist "lib\capture_system_or_process_audio" exit /b 0
  rem 旧版本 Python 和 32 位 Python 只支持设备回环。
  "%PYEXE%" -c "import sys; sys.exit(0 if sys.version_info < (3, 11) or sys.maxsize <= 2**32 else 1)"
  if not errorlevel 1 exit /b 0
)

echo.
echo 正在安装缺少的依赖（约 30 秒，需要联网）...
echo.
"%PYEXE%" -m pip install --disable-pip-version-check --no-input --target lib -r requirements.txt
if errorlevel 1 (
  echo.
  echo [错误] 依赖安装失败，请检查网络后重试。
  echo 也可以手动执行:  %PYEXE% -m pip install --target lib -r requirements.txt
  echo.
  exit /b 1
)
if not exist "lib\pyaudiowpatch" (
  echo [错误] 依赖装完但目录不对，请删掉 lib 文件夹重试。
  exit /b 1
)
echo 依赖安装完成。
exit /b 0
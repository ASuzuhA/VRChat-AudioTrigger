@echo off
setlocal DisableDelayedExpansion
if not defined AT_ACTION exit /b 1
pushd "%~dp0" || exit /b 1
set "AT_CP="
for /f "tokens=2 delims=:" %%C in ('chcp') do set "AT_CP=%%C"
chcp 65001 >nul
set "AT_LANG=en"
set "AT_RC=1"
set "AT_SCRIPT="
set "AT_FLAGS="
set "AT_EXE=AudioTrigger.exe"
set "AT_PS=%SystemRoot%\System32\WindowsPowerShell\v1.0\powershell.exe"

if "%AT_ACTION%"=="admin" goto packaged
if not exist "audiotrigger.py" goto packaged
call .\_deps.bat
if errorlevel 2 goto no_python
if errorlevel 1 goto wait
set "AT_EXE=%PYEXE%"
set "AT_SCRIPT=audiotrigger.py"
goto dispatch

:no_python
call :ui_language
if "%AT_LANG%"=="zh" (
  echo [错误] 未找到 Python。请安装 64 位 Python 3.11 或更高版本，并勾选 "Add python.exe to PATH"。
) else (
  echo [Error] Python was not found. Install 64-bit Python 3.11 or later and select "Add python.exe to PATH".
)
echo https://www.python.org/downloads/
goto wait

:packaged
rem Match i18n.py even on PCs where Windows PowerShell has its own UI language.
call :ui_language
if not exist "AudioTrigger.exe" (
  if "%AT_LANG%"=="zh" (echo [错误] 当前文件夹中找不到 AudioTrigger.exe。) else (echo [Error] AudioTrigger.exe was not found in this folder.)
  goto wait
)
if "%AT_ACTION%"=="admin" goto admin

:dispatch
if "%AT_ACTION%"=="test" (
  if "%AT_LANG%"=="zh" (title 测试模式（只显示命中，不点击）) else (title AudioTrigger - Test mode, no input)
  set "AT_FLAGS=--test"
) else if "%AT_ACTION%"=="doctor" (
  if "%AT_LANG%"=="zh" (title 声音触发器 - 诊断) else (title AudioTrigger - Diagnostics)
  if defined AT_SCRIPT (set "AT_SCRIPT=doctor.py") else (set "AT_FLAGS=--doctor")
) else if "%AT_ACTION%"=="start" (
  if "%AT_LANG%"=="zh" (title VRChat 钓鱼 - 声音触发器) else (title VRChat - AudioTrigger)
) else (
  goto done
)
"%AT_EXE%" %AT_SCRIPT% %AT_FLAGS% %*
set "AT_RC=%ERRORLEVEL%"
rem The source version of doctor.py waits for Enter itself.
if "%AT_SCRIPT%"=="doctor.py" goto done
if "%AT_ACTION%"=="start" (
  if "%AT_LANG%"=="zh" (echo 程序已退出。) else (echo AudioTrigger has exited.)
)
goto wait

:admin
if "%AT_LANG%"=="zh" (
  title AudioTrigger - 管理员
  echo 正在请求管理员权限，请在弹出的窗口中点击“是”。
) else (
  title AudioTrigger - Administrator
  echo Select Yes when Windows asks for administrator permission.
)
"%AT_PS%" -NoProfile -NonInteractive -Command "Start-Process -FilePath (Join-Path $PWD 'AudioTrigger.exe') -WorkingDirectory $PWD.Path -Verb RunAs -ErrorAction Stop"
set "AT_RC=%ERRORLEVEL%"
if "%AT_RC%"=="0" goto done
if "%AT_LANG%"=="zh" (echo 启动失败，请右键点击 AudioTrigger.exe，选择“以管理员身份运行”。) else (echo Could not start AudioTrigger.exe. Right-click it and select Run as administrator.)

:wait
if "%AT_LANG%"=="zh" (echo 按任意键继续...) else (echo Press any key to continue...)
pause >nul

:done
if defined AT_CP chcp %AT_CP% >nul
popd
exit /b %AT_RC%

:ui_language
"%AT_PS%" -NoProfile -NonInteractive -Command "$api = Add-Type -Name AudioTriggerLanguage -Namespace AT -MemberDefinition '[System.Runtime.InteropServices.DllImport(\"kernel32.dll\")] public static extern ushort GetUserDefaultUILanguage();' -PassThru; if (($api::GetUserDefaultUILanguage() -band 1023) -eq 4) {exit 42}" 2>nul
if "%ERRORLEVEL%"=="42" set "AT_LANG=zh"
exit /b 0

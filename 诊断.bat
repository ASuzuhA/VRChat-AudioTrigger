@echo off
setlocal DisableDelayedExpansion
set "AT_ACTION=doctor"
"%~dp0_launch.bat" %*

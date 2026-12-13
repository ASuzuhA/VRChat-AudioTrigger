@echo off
setlocal DisableDelayedExpansion
set "AT_ACTION=test"
"%~dp0_launch.bat" %*

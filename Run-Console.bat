@echo off
setlocal
chcp 65001 >nul
title fNIRS Hyperscanning - Console
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-FNIRS.ps1" -Console
set "FNIRS_EXIT=%ERRORLEVEL%"
echo.
if not defined FNIRS_NO_PAUSE pause
exit /b %FNIRS_EXIT%

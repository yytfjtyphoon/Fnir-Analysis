@echo off
setlocal
chcp 65001 >nul
title fNIRS Hyperscanning - Local Analysis
powershell.exe -NoLogo -NoProfile -ExecutionPolicy Bypass -File "%~dp0Run-FNIRS.ps1"
set "FNIRS_EXIT=%ERRORLEVEL%"
echo.
if not defined FNIRS_NO_PAUSE pause
exit /b %FNIRS_EXIT%

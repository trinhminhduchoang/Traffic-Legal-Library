@echo off
setlocal
cd /d "%~dp0"
where powershell.exe >nul 2>&1
if errorlevel 1 (
    echo Khong tim thay Windows PowerShell. Hay chay Windows PowerShell truc tiep.
    exit /b 1
)
powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%~dp0setup_windows.ps1"
exit /b %ERRORLEVEL%

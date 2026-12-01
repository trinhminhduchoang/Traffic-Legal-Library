@echo off
setlocal
cd /d "%~dp0"

for %%P in (python python3 "py -3") do (
    %%~P -c "import sys, tkinter; raise SystemExit(0 if sys.version_info >= (3, 10) else 1)" >nul 2>&1
    if not errorlevel 1 (
        %%~P main.py
        if errorlevel 1 (
            echo.
            echo Ung dung ket thuc do co loi. Kiem tra logs\trafficlaw.log.
            pause
            exit /b 1
        )
        exit /b 0
    )
)

echo Khong tim thay Python 3.10+ co Tkinter.
echo Hay cai Python tu https://www.python.org/downloads/windows/ (tich Add python.exe to PATH).
pause
exit /b 1

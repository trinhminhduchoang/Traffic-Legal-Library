@echo off
setlocal
cd /d "%~dp0..\.."
if not exist .venv\Scripts\python.exe (
  echo Hay chay scripts\windows\setup_windows.bat truoc.
  pause
  exit /b 1
)
call .venv\Scripts\activate.bat
python -m compileall -q .
if errorlevel 1 exit /b 1
python -m unittest discover -s tests -v
exit /b %errorlevel%

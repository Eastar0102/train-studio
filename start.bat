@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  먼저 install.bat 을 실행해 주세요. / Run install.bat first.
  pause & exit /b 1
)
".venv\Scripts\python.exe" run.py %*
if errorlevel 1 pause

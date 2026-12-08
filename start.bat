@echo off
chcp 65001 >nul
cd /d "%~dp0"
if not exist ".venv\Scripts\python.exe" (
  echo  처음 실행이라 필요한 프로그램부터 설치할게요. / First run: installing first.
  call install.bat
  if not exist ".venv\Scripts\python.exe" exit /b 1
)
".venv\Scripts\python.exe" run.py %*
if errorlevel 1 pause

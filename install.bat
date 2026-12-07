@echo off
chcp 65001 >nul
setlocal
cd /d "%~dp0"
echo.
echo  학습 스튜디오 설치 / Train Studio setup
echo  ----------------------------------------

rem --- find Python 3.10+ ---
set "PY="
where py >nul 2>nul && set "PY=py -3"
if not defined PY where python >nul 2>nul && set "PY=python"
if not defined PY (
  echo  [!] 파이썬을 찾지 못했어요. https://www.python.org 에서 3.10~3.12 버전을 설치해 주세요.
  echo      Python not found. Install Python 3.10-3.12 from python.org.
  pause & exit /b 1
)
%PY% -c "import sys; sys.exit(0 if (3,10) <= sys.version_info[:2] <= (3,12) else 1)"
if errorlevel 1 (
  echo  [!] 파이썬 3.10~3.12 버전이 필요해요. / Python 3.10-3.12 is required.
  %PY% --version
  pause & exit /b 1
)

rem --- virtual environment ---
if not exist ".venv\Scripts\python.exe" (
  echo  가상환경 만드는 중... / creating .venv
  %PY% -m venv .venv || (pause & exit /b 1)
)
set "VPY=.venv\Scripts\python.exe"
"%VPY%" -m pip install --upgrade pip

rem --- PyTorch: CUDA build when an NVIDIA GPU is present ---
set "TORCH_INDEX="
nvidia-smi >nul 2>nul && set "TORCH_INDEX=https://download.pytorch.org/whl/cu126"
nvidia-smi --query-gpu=name --format=csv,noheader 2>nul | findstr /c:"RTX 50" >nul && set "TORCH_INDEX=https://download.pytorch.org/whl/cu128"
if defined TORCH_INDEX (
  echo  NVIDIA 그래픽카드용 PyTorch 설치 중... / installing CUDA PyTorch
  "%VPY%" -m pip install torch --index-url %TORCH_INDEX% || (pause & exit /b 1)
) else (
  echo  그래픽카드를 찾지 못해 CPU용 PyTorch를 설치해요. / no NVIDIA GPU, installing CPU PyTorch
  "%VPY%" -m pip install torch || (pause & exit /b 1)
)

echo  나머지 패키지 설치 중... / installing requirements
"%VPY%" -m pip install -r requirements.txt || (pause & exit /b 1)

where ffmpeg >nul 2>nul || echo  [참고] ffmpeg가 있으면 mp3/m4a 변환이 더 빠르고 안정적이에요. 없어도 동작해요.

echo.
echo  설치가 끝났어요. start.bat 을 실행하세요. / Done. Run start.bat.
pause

@echo off
rem Cai TA-TV: tao moi truong Python rieng, tai model AI (khoang 3 GB, chi mot lan).
setlocal
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Dang cai uv...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" || goto :failed
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
if not exist loopback.exe (
  echo Thieu loopback.exe. Hay tai ban zip o trang Releases thay vi tai ma nguon.
  goto :failed
)
set "DATA=%LOCALAPPDATA%\TA-TV"
if not exist "%DATA%" mkdir "%DATA%"
if not exist "%DATA%\.venv\Scripts\python.exe" uv venv --python 3.12 "%DATA%\.venv" || goto :failed
uv pip install --python "%DATA%\.venv\Scripts\python.exe" -r requirements.txt || goto :failed
echo Dang tai model AI, co the mat vai phut...
set "HF_HOME=%DATA%\models"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "PYTHONUTF8=1"
"%DATA%\.venv\Scripts\python.exe" -I -X utf8 ..\core\ai_helper.py --download || goto :failed
echo.
echo Xong. Bam dup vao TA-TV.bat de mo.
if not defined CI pause
exit /b 0
:failed
echo.
echo Cai dat that bai. Xem loi o tren.
if not defined CI pause
exit /b 1

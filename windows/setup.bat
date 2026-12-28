@echo off
rem Set up BabelBooth: private Python environment and AI models (about 2.5 GB, once).
setlocal
cd /d "%~dp0"
where uv >nul 2>nul
if errorlevel 1 (
  echo Installing uv...
  powershell -NoProfile -ExecutionPolicy Bypass -Command "irm https://astral.sh/uv/install.ps1 | iex" || goto :failed
  set "PATH=%USERPROFILE%\.local\bin;%PATH%"
)
if not exist loopback.exe (
  echo loopback.exe is missing. Download the zip from the Releases page, not the source code.
  goto :failed
)
set "DATA=%LOCALAPPDATA%\BabelBooth"
if not exist "%DATA%" mkdir "%DATA%"
if not exist "%DATA%\.venv\Scripts\python.exe" uv venv --python 3.12 "%DATA%\.venv" || goto :failed
uv pip install --python "%DATA%\.venv\Scripts\python.exe" -r requirements.txt --overrides ..\core\unused.txt || goto :failed
echo Downloading AI models, this can take several minutes...
set "HF_HOME=%DATA%\models"
set "HF_HUB_DISABLE_TELEMETRY=1"
set "PYTHONUTF8=1"
"%DATA%\.venv\Scripts\python.exe" -I -X utf8 ..\core\ai_helper.py --download || goto :failed
echo.
echo Done. Double-click BabelBooth.bat to start.
if not defined CI pause
exit /b 0
:failed
echo.
echo Setup failed. See the error above.
if not defined CI pause
exit /b 1

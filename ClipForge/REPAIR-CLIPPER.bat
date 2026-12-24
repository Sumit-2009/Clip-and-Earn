@echo off
setlocal
cd /d "%~dp0"
if exist "%LOCALAPPDATA%\ClipForge-Sumit\venv\Scripts\activate.bat" call "%LOCALAPPDATA%\ClipForge-Sumit\venv\Scripts\activate.bat"
py -3.13 -I "%~dp0scripts\windows.py" repair %*
if errorlevel 1 (
  echo See the message above.
  if not defined CLIPFORGE_TEST pause
  exit /b 1
)
exit /b 0

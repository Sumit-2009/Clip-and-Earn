@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\ClipForge-Sumit\venv\Scripts\python.exe"
set "PATH=%LOCALAPPDATA%\ClipForge-Sumit\bin;%PATH%"
set "PYTHONUTF8=1"
set "NEXT_TELEMETRY_DISABLED=1"
"%PY%" scripts\build_inputs.py || goto failed
node desktop\icon.cjs || goto failed
"%PY%" scripts\build_release.py || goto failed
echo Completed.
exit /b 0
:failed
echo Failed. See BUILD_GUIDE.md and the message above.
exit /b 1

@echo off
setlocal
cd /d "%~dp0"
set "PY=%LOCALAPPDATA%\ClipForge-Sumit\venv\Scripts\python.exe"
set "PATH=%LOCALAPPDATA%\ClipForge-Sumit\bin;%PATH%"
set "PYTHONUTF8=1"
set "NEXT_TELEMETRY_DISABLED=1"
"%PY%" -m pytest backend\tests -ra --tb=short || goto failed
cd frontend || goto failed
call npm.cmd run lint || goto failed
call node_modules\.bin\tsc.cmd --noEmit || goto failed
echo Completed.
exit /b 0
:failed
echo Failed. See BUILD_GUIDE.md and the message above.
exit /b 1

@echo off
setlocal
cd /d "%~dp0"

if exist "dist\LANFileTransfer.exe" (
    start "" "dist\LANFileTransfer.exe"
    exit /b 0
)

where py >nul 2>nul
if %errorlevel%==0 (
    start "" py -3 "%~dp0test1.py"
    exit /b 0
)

where pythonw >nul 2>nul
if %errorlevel%==0 (
    start "" pythonw "%~dp0test1.py"
    exit /b 0
)

where python >nul 2>nul
if %errorlevel%==0 (
    python "%~dp0test1.py"
    exit /b %errorlevel%
)

echo [ERROR] Neither dist\LANFileTransfer.exe nor Python 3 was found.
pause
exit /b 1

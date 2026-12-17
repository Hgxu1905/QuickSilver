@echo off
setlocal enabledelayedexpansion

cd /d "%~dp0"

echo [1/4] Checking Python...
set "PY_CMD="
if /I "%~1"=="x86" (
    for %%V in (3.12-32 3.13-32 3.11-32 3-32) do (
        if not defined PY_CMD (
            py -%%V -c "import sys" >nul 2>nul && set "PY_CMD=py -%%V"
        )
    )
    if not defined PY_CMD (
        echo [ERROR] 32-bit Python not found via py launcher. Install Python 3.12 32-bit ^(x86^) for universal Windows EXE.
        exit /b 1
    )
) else (
    for %%V in (3.12 3.13 3.11 3.10 3) do (
        if not defined PY_CMD (
            py -%%V -c "import sys" >nul 2>nul && set "PY_CMD=py -%%V"
        )
    )
    if not defined PY_CMD (
        where python >nul 2>nul
        if %errorlevel% neq 0 (
            echo [ERROR] Python 3 not found in PATH.
            exit /b 1
        )
        set "PY_CMD=python"
    )
)
for /f "delims=" %%P in ('%PY_CMD% -c "import sys, struct; print(f\"{sys.version.split()[0]} ({struct.calcsize('P')*8}-bit)\")"') do echo Using Python %%P

echo [2/4] Preparing build virtual environment...
if not exist ".venv_build" (
    %PY_CMD% -m venv .venv_build
    if errorlevel 1 exit /b 1
)
set "VENV_PY=.venv_build\Scripts\python.exe"

"%VENV_PY%" -m pip install --upgrade pip
if errorlevel 1 exit /b 1
"%VENV_PY%" -m pip install -r requirements-build.txt
if errorlevel 1 exit /b 1

echo [3/4] Running tests before build...
"%VENV_PY%" -m unittest discover -s tests -p "test_*.py" -v
if errorlevel 1 exit /b 1

echo [4/4] Building standalone Windows EXE...
if exist "build" rmdir /s /q "build"
if exist "dist\LANFileTransfer.exe" del /f /q "dist\LANFileTransfer.exe"

"%VENV_PY%" -m PyInstaller --noconfirm --clean packaging\lan_file_transfer.spec
if errorlevel 1 exit /b 1

if not exist "dist\LANFileTransfer.exe" (
    echo [ERROR] dist\LANFileTransfer.exe was not produced.
    exit /b 1
)

echo [SUCCESS] Built dist\LANFileTransfer.exe
endlocal

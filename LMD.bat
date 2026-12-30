@echo off
rem Double-click to start on Windows. See launch.py.
setlocal
cd /d "%~dp0"

for %%P in ("py -3" "python" "python3") do (
    %%~P -c "import sys; sys.exit(sys.version_info < (3, 10))" >nul 2>&1 && (
        set "PYTHON=%%~P"
        goto found
    )
)
echo Python 3.10 or newer is required. Install it from https://www.python.org/downloads/
echo or run: winget install Python.Python.3.13
pause
exit /b 1

:found
%PYTHON% launch.py %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" (
    echo.
    echo LMD stopped unexpectedly. Details are above.
    pause
)
exit /b %CODE%

@echo off
rem Double-click to start on Windows. Finds or installs Python; launch.py does the rest.
setlocal
cd /d "%~dp0"

call :find_python
if defined PYTHON goto run

echo LMD needs Python 3.11 or newer, and it isn't installed.
where winget >nul 2>&1 || goto manual
set "ANSWER="
echo.%* | findstr /c:"--yes" >nul && set "ANSWER=y"
if not defined ANSWER set /p "ANSWER=Install it now? (Y/N) "
if /i not "%ANSWER:~0,1%"=="y" goto manual
winget install --id Python.Python.3.13 --exact --source winget --scope user --silent --accept-package-agreements --accept-source-agreements
call :find_python
if defined PYTHON goto run
echo Python could not be installed. See above.

:manual
echo Install Python from https://www.python.org/downloads/ and start LMD again.
pause
exit /b 1

:run
%PYTHON% launch.py %*
set "CODE=%errorlevel%"
if not "%CODE%"=="0" (
    echo.
    echo LMD stopped unexpectedly. Details are above.
    pause
)
exit /b %CODE%

:find_python
set "PYTHON="
call :try python
call :try py -3
call :try python3
rem A Python installed a moment ago is not in this window's PATH yet.
call :try "%LOCALAPPDATA%\Programs\Python\Python313\python.exe"
call :try "%ProgramFiles%\Python313\python.exe"
exit /b 0

:try
if defined PYTHON exit /b 0
%* -c "import sys; sys.exit(sys.version_info < (3, 11))" >nul 2>&1 && set PYTHON=%*
exit /b 0

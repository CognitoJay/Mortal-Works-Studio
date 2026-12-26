@echo off
setlocal
if exist "%~dp0Runtime\python.exe" (
    "%~dp0Runtime\python.exe" -I -B "%~dp0Engine\setup_cmu.py" %*
) else (
    python -I -B "%~dp0Engine\setup_cmu.py" %*
)
set "result=%errorlevel%"
if "%~1"=="" if not defined MW_BATCH pause
exit /b %result%

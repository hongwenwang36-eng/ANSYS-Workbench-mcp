@echo off
setlocal
powershell.exe -NoProfile -ExecutionPolicy RemoteSigned -File "%~dp0setup.ps1" %*
if errorlevel 1 (
    echo Setup failed. Review the message above.
    if "%~1"=="" pause
    exit /b 1
)
exit /b 0

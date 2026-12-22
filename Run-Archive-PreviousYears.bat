@echo off
setlocal

set "SCRIPT=D:\Personal_Softwares\finance-tracker\Archive-PreviousYears.ps1"

if not exist "%SCRIPT%" (
    echo Could not find the PowerShell script:
    echo %SCRIPT%
    pause
    exit /b 1
)

powershell.exe -NoProfile -ExecutionPolicy Bypass -File "%SCRIPT%"

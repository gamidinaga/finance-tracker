@echo off
cd /d "D:\Personal_Softwares\finance-tracker"
start "" pythonw "D:\Personal_Softwares\finance-tracker\app.py"
timeout /t 2 /nobreak >nul
start "" "http://finance-tracker.local:5000/dashboard"


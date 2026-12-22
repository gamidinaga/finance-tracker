# Personal Finance Tracker - Setup Guide

This guide is for running the application locally on a Windows computer. Each person should use their own copy of the source code and their own data folder.

## What you need

- Windows 10 or 11.
- Python 3.10 or later. Python 3.12 was used to verify this setup.
- A modern browser such as Microsoft Edge, Google Chrome, or Firefox.
- Microsoft Excel is optional. The application reads and writes `.xlsx` files using Python; Excel does not need to be installed.

## 1. Get the source code

Copy or extract the project folder to a location on your computer, for example:

`C:\Users\Alice\Documents\finance-tracker`

Avoid running separate copies of the application against the same data files at the same time.

## 2. Choose and configure your data folder

The application stores its Excel workbooks outside the source-code folder. Open `excel_service.py` and update `BASE_DATA_DIR` near the top of the file to a folder that belongs to your Windows account. For example:

```python
BASE_DATA_DIR = r"C:\Users\Alice\Documents\FinanceTrackerData"
```

Use a Python raw string (`r"..."`) and replace `Alice` with your Windows account folder name. The application creates the folder and required workbooks as needed.

If you are moving existing data, copy it into this data folder before starting the application. Keep the existing layout and filenames:

```text
FinanceTrackerData\
  2025\
    January.xlsx
    ...
  2026\
    January.xlsx
    ...
  Loans.xlsx
  Land_Details.xlsx
  Property_Taxes.xlsx
```

Only copy the years and files you actually have. Back up the data folder before moving it or using a new version of the application. Do not open a workbook in Excel while the application is saving to it.

## 3. Check Python and install dependencies

Open Command Prompt or PowerShell. Check that Python is installed:

```powershell
python --version
```

If `python` is not recognized, try `py --version`. If neither command works, install Python 3.10 or later from [python.org](https://www.python.org/downloads/windows/). During installation, enable the option to install the Python launcher (`py`) and add Python to `PATH`.

Change to the project folder (adjust the example path):

```powershell
cd "C:\Users\Alice\Documents\finance-tracker"
```

Create a project-specific environment and install the listed dependencies:

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

The application requires Flask, openpyxl, and winotify for scheduled Windows desktop notifications; versions are recorded in `requirements.txt`.

## 4. Start the application

From the project folder, run:

```powershell
.\.venv\Scripts\python.exe app.py
```

Keep the terminal window open while using the app. In a browser on the same computer, open:

`http://127.0.0.1:5000/dashboard`

To stop the app, focus the terminal window and press `Ctrl+C`.

The provided `Launch_Finance_Tracker.bat` uses the original installation path `D:\Personal_Softwares\finance-tracker` and opens `http://finance-tracker.local:5000/dashboard`. If you copy the project to another folder, update the two project paths in the batch file. The custom hostname must also resolve to this computer; otherwise, open `http://127.0.0.1:5000/dashboard` manually after starting the server.

## 5. Enable scheduled loan reminders

The Savings & Reminders page shows active loans due within seven days or overdue. Browser notifications require the page to be open and browser permission to be enabled.

To receive Windows desktop notifications while the Finance Tracker app is closed, register the daily Task Scheduler task from PowerShell in the project directory:

```powershell
.\Register_Loan_Reminder_Task.ps1 -RunAt "9:00AM"
```

The task runs as the current user, requires that user to be signed in, and reads `Loans.xlsx` without modifying it. The default reminder window is seven days. A loan without a valid Last Payment Date cannot have a calculated reminder and is listed for attention in the app. Remove the task with:

```powershell
.\Unregister_Loan_Reminder_Task.ps1
```

## Notes and troubleshooting

- The application is a local, single-computer application. It listens on `127.0.0.1`; do not change this to `0.0.0.0` or expose the development server to the internet or a shared network.
- If the page does not load, check that the server is still running in the terminal and that another program is not already using port `5000`.
- If Python reports `ModuleNotFoundError`, install dependencies using the `.venv` Python command above from the project folder.
- If the app cannot save a workbook, close that workbook in Excel and make sure the configured data folder is writable.
- Each person should use a separate data folder. The app has no user accounts or multi-user data access controls.

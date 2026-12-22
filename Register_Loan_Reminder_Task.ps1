param(
    [string]$RunAt = "9:00AM"
)

$ErrorActionPreference = "Stop"
$projectRoot = $PSScriptRoot
$workerPath = Join-Path $projectRoot "loan_reminder_worker.py"
$venvPythonw = Join-Path $projectRoot ".venv\Scripts\pythonw.exe"

if (-not (Test-Path $workerPath)) {
    throw "Loan reminder worker not found: $workerPath"
}

if (Test-Path $venvPythonw) {
    $pythonw = $venvPythonw
} else {
    $pythonwCommand = Get-Command pythonw.exe -ErrorAction SilentlyContinue
    if (-not $pythonwCommand) {
        throw "pythonw.exe was not found. Install the project dependencies and ensure Python is on PATH."
    }
    $pythonw = $pythonwCommand.Source
}

$taskName = "PersonalFinanceTracker-LoanReminders"
$action = New-ScheduledTaskAction `
    -Execute $pythonw `
    -Argument ('"{0}"' -f $workerPath) `
    -WorkingDirectory $projectRoot
$trigger = New-ScheduledTaskTrigger -Daily -At $RunAt
$settings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit (New-TimeSpan -Minutes 5)
$principal = New-ScheduledTaskPrincipal -UserId "$env:USERDOMAIN\$env:USERNAME" -LogonType Interactive -RunLevel Limited

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Principal $principal `
    -Description "Shows Windows notifications for upcoming Finance Tracker loan payments." `
    -Force | Out-Null

Write-Output "Registered '$taskName' to run daily at $RunAt for the current user."
Write-Output "Notifications require the user to be signed in. To remove the task, run Unregister_Loan_Reminder_Task.ps1."

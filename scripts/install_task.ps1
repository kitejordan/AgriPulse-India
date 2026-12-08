# Register a daily Windows scheduled task that runs daily_sync.ps1 at 9:30 PM.
# Run once:  powershell -ExecutionPolicy Bypass -File .\scripts\install_task.ps1
# Remove:    Unregister-ScheduledTask -TaskName "AgriPulse daily sync" -Confirm:$false

param(
    [string]$Time = "9:30PM"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
$script = Join-Path $PSScriptRoot "daily_sync.ps1"
$taskName = "AgriPulse daily sync"

$action = New-ScheduledTaskAction `
    -Execute "powershell.exe" `
    -Argument "-NoProfile -ExecutionPolicy Bypass -File `"$script`"" `
    -WorkingDirectory $root

$trigger = New-ScheduledTaskTrigger -Daily -At $Time

# StartWhenAvailable: if the PC was off at 9:30 PM, run as soon as it is on again.
$settings = New-ScheduledTaskSettingsSet `
    -StartWhenAvailable `
    -AllowStartIfOnBatteries `
    -DontStopIfGoingOnBatteries `
    -RunOnlyIfNetworkAvailable `
    -ExecutionTimeLimit (New-TimeSpan -Minutes 30)

Register-ScheduledTask `
    -TaskName $taskName `
    -Action $action `
    -Trigger $trigger `
    -Settings $settings `
    -Description "Fetch mandi prices and push them to GitHub (AgriPulse India)." `
    -Force | Out-Null

Write-Host "Scheduled '$taskName' daily at $Time."
Write-Host "Test it now with:  Start-ScheduledTask -TaskName '$taskName'"
Write-Host "Logs are written to $root\logs"

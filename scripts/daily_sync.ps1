# Fetch today's mandi prices and push them to GitHub.
# Run by Windows Task Scheduler (see install_task.ps1) or by hand:
#   powershell -ExecutionPolicy Bypass -File .\scripts\daily_sync.ps1
#
# Why this runs on your PC and not on GitHub: data.gov.in does not answer
# connections from GitHub's servers outside India, but it does from here.

param(
    [string]$Branch = "main"
)

$ErrorActionPreference = "Stop"
$root = Split-Path -Parent $PSScriptRoot
Set-Location $root

$logDir = Join-Path $root "logs"
New-Item -ItemType Directory -Force -Path $logDir | Out-Null
Start-Transcript -Path (Join-Path $logDir ("sync-" + (Get-Date -Format "yyyy-MM-dd") + ".log")) -Append | Out-Null

function Invoke-Step {
    # Run a command and stop the script if it fails.
    param([string]$Label, [scriptblock]$Command)
    Write-Host "== $Label"
    & $Command
    if ($LASTEXITCODE -ne 0) { throw "$Label failed (exit code $LASTEXITCODE)." }
}

try {
    $python = Join-Path $root ".venv\Scripts\python.exe"
    if (-not (Test-Path $python)) {
        throw "Python environment not found at $python. Follow 'Run it on your computer' in the README first."
    }

    Invoke-Step "Fetch prices" { & $python -m agripulse --verbose fetch }

    git add data/prices
    git diff --staged --quiet
    if ($LASTEXITCODE -eq 0) {
        Write-Host "No new data to commit."
        return
    }

    $today = Get-Date -Format "yyyy-MM-dd"
    Invoke-Step "Commit" { git commit -m "data: mandi prices $today" }
    Invoke-Step "Update from GitHub" { git pull --rebase --autostash origin $Branch }
    Invoke-Step "Push to GitHub" { git push origin $Branch }
    Write-Host "Done."
}
catch {
    Write-Host "SYNC FAILED: $($_.Exception.Message)"
    exit 1
}
finally {
    Stop-Transcript | Out-Null
}

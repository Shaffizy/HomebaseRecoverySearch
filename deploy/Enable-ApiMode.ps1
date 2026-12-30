#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$Task = Get-ScheduledTask -TaskName HomebaseRecoverySearch -ErrorAction Stop
Push-Location $ProjectRoot
try {
    # Only account-list pages are downloaded, including their supplied balances.
    # No CASA/customer detail calls are made during directory preparation.
    Write-Host 'Preparing name/account search from the API account list. This runs once and may take a little time.'
    & '.\.venv\Scripts\python.exe' -m backend.account_directory
    if ($LASTEXITCODE -ne 0) { throw 'API directory refresh failed. The previous data source is unchanged. Check the API key/network or the displayed cooldown.' }
    & '.\.venv\Scripts\python.exe' -m backend.data_source api
    if ($LASTEXITCODE -ne 0) { throw 'Could not select API mode.' }
    if ($Task.State -eq 'Running') { Stop-ScheduledTask -TaskName HomebaseRecoverySearch }
    for ($Attempt=0; $Attempt -lt 20; $Attempt++) {
        if ((Get-ScheduledTask -TaskName HomebaseRecoverySearch).State -ne 'Running') { break }
        Start-Sleep -Milliseconds 250
    }
    if ((Get-ScheduledTask -TaskName HomebaseRecoverySearch).State -eq 'Running') { throw 'The previous task is still stopping. Wait, then start it from Task Scheduler.' }
    Start-ScheduledTask -TaskName HomebaseRecoverySearch
    Write-Host 'API table and name/account search enabled. Details are requested only when View details is opened.'
    Write-Host 'Refresh http://10.10.5.133:8014. Status remains hidden.'
} finally { Pop-Location }

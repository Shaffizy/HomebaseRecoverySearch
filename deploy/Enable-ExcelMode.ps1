#Requires -RunAsAdministrator
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (-not (Test-Path -LiteralPath (Join-Path $ProjectRoot 'private\recovery.sqlite3'))) {
    throw 'Copy the private Excel import recovery.sqlite3 into this project private folder first. It is not included on GitHub.'
}
Push-Location $ProjectRoot
try {
    & '.\.venv\Scripts\python.exe' -m backend.data_source sqlite
    if ($LASTEXITCODE -ne 0) { throw 'The Excel import could not be validated. The data source was not switched.' }
    $Task = Get-ScheduledTask -TaskName HomebaseRecoverySearch -ErrorAction Stop
    if ($Task.State -eq 'Running') { Stop-ScheduledTask -TaskName HomebaseRecoverySearch }
    # Allow the previous worker to stop before starting the replacement.
    for ($Attempt=0; $Attempt -lt 20; $Attempt++) {
        if ((Get-ScheduledTask -TaskName HomebaseRecoverySearch).State -ne 'Running') { break }
        Start-Sleep -Milliseconds 250
    }
    if ((Get-ScheduledTask -TaskName HomebaseRecoverySearch).State -eq 'Running') { throw 'The previous task is still stopping. Wait, then start it from Task Scheduler.' }
    Start-ScheduledTask -TaskName HomebaseRecoverySearch
    Write-Host 'Excel mode selected. API lookups and background API requests are disabled in the new process.'
    Write-Host 'Refresh http://10.10.5.133:8014. Existing comments and API configuration were preserved.'
} finally { Pop-Location }

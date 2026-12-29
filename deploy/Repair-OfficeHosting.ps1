#Requires -RunAsAdministrator
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
Import-Module WebAdministration
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$SiteName = 'HomebaseRecoverySearch'
$Site = Get-Website -Name $SiteName
if (-not $Site) { throw 'The Recovery Search IIS site does not exist. Finish installation first.' }
$ExpectedSitePath = (Resolve-Path -LiteralPath (Join-Path $ProjectRoot 'deploy\iis-site')).Path
$ActualSitePath = [Environment]::ExpandEnvironmentVariables($Site.physicalPath)
if ((Resolve-Path -LiteralPath $ActualSitePath).Path -ne $ExpectedSitePath) { throw 'The site points outside this project. No configuration was changed.' }
$Hosting = Get-Content -LiteralPath (Join-Path $ProjectRoot 'private\office-hosting.json') -Raw | ConvertFrom-Json
$Origin = [uri]$Hosting.publicOrigin
if ($Origin.Scheme -notin @('http','https')) { throw 'Invalid saved office origin.' }
if ($Origin.Scheme -eq 'http' -and $Hosting.allowOfficeHttp -ne $true) { throw 'Office HTTP was not enabled in the existing configuration.' }
$ConfigPath = Join-Path $ExpectedSitePath 'web.config'
[xml]$ConfigXml = Get-Content -LiteralPath $ConfigPath -Raw
$Access = $ConfigXml.SelectSingleNode('/configuration/system.webServer/security/access')
if ($null -ne $Access) {
    $BackupPath = Join-Path $ProjectRoot ('private\iis-config-before-repair-' + (Get-Date -Format 'yyyyMMddHHmmss') + '.xml')
    Copy-Item -LiteralPath $ConfigPath -Destination $BackupPath
    $null = $Access.ParentNode.RemoveChild($Access)
    $ConfigXml.Save($ConfigPath)
}
$SslRequirement = if ($Origin.Scheme -eq 'https') { 'Ssl' } else { 'None' }
# Site-scoped server configuration: do not unlock this section server-wide.
Set-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Location $SiteName -Filter 'system.webServer/security/access' -Name sslFlags -Value $SslRequirement
Write-Host 'Repaired the locked access section for HomebaseRecoverySearch only.'
Write-Host 'Proxy secret and Windows group authorization were preserved.'
$Task = Get-ScheduledTask -TaskName $SiteName -ErrorAction SilentlyContinue
if ($Task) {
    if ($Task.State -ne 'Running') { Start-ScheduledTask -TaskName $SiteName }
    Get-ScheduledTask -TaskName $SiteName | Select-Object TaskName,State
} else {
    Write-Warning 'No background task exists yet. Send the installer output so setup can be completed.'
}
Write-Host "Refresh $($Hosting.publicOrigin) in the browser."

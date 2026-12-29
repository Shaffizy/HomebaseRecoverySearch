#Requires -RunAsAdministrator
[CmdletBinding()]
param()
$ErrorActionPreference = 'Stop'
$SiteName = 'HomebaseRecoverySearch'
$NetworkAddress = '10.10.5.0'
$NetworkMask = '255.255.255.0'
$NetworkCidr = '10.10.5.0/24'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
Import-Module WebAdministration
if (-not [Environment]::Is64BitProcess) { throw 'Open 64-bit Windows PowerShell as Administrator, then run this command again.' }
$IisAssemblyPath = Join-Path $env:windir 'System32\inetsrv\Microsoft.Web.Administration.dll'
if (-not (Test-Path -LiteralPath $IisAssemblyPath)) { throw 'The IIS management library is missing. Install the IIS Management Scripts and Tools feature (Web-Scripting-Tools), then retry.' }
Add-Type -Path $IisAssemblyPath
# Verify assembly loading before stopping the site or editing configuration.
$LibraryCheck = [Microsoft.Web.Administration.ServerManager]::new()
$LibraryCheck.Dispose()
$Site = Get-Website -Name $SiteName
if (-not $Site) { throw 'Recovery Search has not been installed. No access settings were changed.' }
$SitePath = (Resolve-Path -LiteralPath (Join-Path $ProjectRoot 'deploy\iis-site')).Path
if ((Resolve-Path -LiteralPath ([Environment]::ExpandEnvironmentVariables($Site.physicalPath))).Path -ne $SitePath) {
    throw 'The IIS site does not point to this project. No access settings were changed.'
}
$PrivatePath = Join-Path $ProjectRoot 'private'
$HostingPath = Join-Path $PrivatePath 'office-hosting.json'
$Hosting = Get-Content -LiteralPath $HostingPath -Raw | ConvertFrom-Json
$Origin = [uri]$Hosting.publicOrigin
if ($Origin.Host -ne '10.10.5.133' -or $Origin.Port -ne 8014) {
    throw 'This command is configured for the existing 10.10.5.133:8014 office site only.'
}
$Feature = Get-WindowsFeature Web-IP-Security
if (-not $Feature.Installed) {
    $InstalledFeature = Install-WindowsFeature Web-IP-Security
    if (-not $InstalledFeature.Success) { throw 'IIS IP restrictions could not be installed. Windows sign-in was not changed.' }
    if ([string]$InstalledFeature.RestartNeeded -eq 'Yes') { throw 'IP restrictions require a server restart. Schedule that restart, then run this command again.' }
}
$ConfigPath = Join-Path $SitePath 'web.config'
[xml]$ConfigXml = Get-Content -LiteralPath $ConfigPath -Raw
$Timestamp = Get-Date -Format 'yyyyMMddHHmmss'
Copy-Item -LiteralPath $ConfigPath -Destination (Join-Path $PrivatePath "iis-before-network-access-$Timestamp.xml")
Copy-Item -LiteralPath $HostingPath -Destination (Join-Path $PrivatePath "hosting-before-network-access-$Timestamp.json")

# Stop this site while changing access. On failure leave it stopped, never open
# an anonymous site before the network restriction has been committed.
if ($Site.State -ne 'Stopped') { Stop-Website -Name $SiteName }
try {
    foreach ($XPath in @('/configuration/system.webServer/security/access','/configuration/system.webServer/security/authorization')) {
        $Node = $ConfigXml.SelectSingleNode($XPath)
        if ($null -ne $Node) { $null = $Node.ParentNode.RemoveChild($Node) }
    }
    $ConfigXml.Save($ConfigPath)
    $Manager = [Microsoft.Web.Administration.ServerManager]::new()
    try {
        $AppHost = $Manager.GetApplicationHostConfiguration()
        $IpSecurity = $AppHost.GetSection('system.webServer/security/ipSecurity',$SiteName)
        $IpSecurity.SetAttributeValue('allowUnlisted',$false)
        $IpSecurity.SetAttributeValue('enableProxyMode',$false)
        $IpSecurity.SetAttributeValue('enableReverseDns',$false)
        $IpSecurity.SetAttributeValue('denyAction','Forbidden')
        $Rules = $IpSecurity.GetCollection()
        $Rules.Clear()
        $Allow = $Rules.CreateElement('add')
        $Allow.SetAttributeValue('ipAddress',$NetworkAddress)
        $Allow.SetAttributeValue('subnetMask',$NetworkMask)
        $Allow.SetAttributeValue('allowed',$true)
        $Rules.Add($Allow)

        $Authorization = $AppHost.GetSection('system.webServer/security/authorization',$SiteName).GetCollection()
        $Authorization.Clear()
        $AnonymousRule = $Authorization.CreateElement('add')
        $AnonymousRule.SetAttributeValue('accessType','Allow')
        $AnonymousRule.SetAttributeValue('users','*')
        $Authorization.Add($AnonymousRule)
        $Anonymous = $AppHost.GetSection('system.webServer/security/authentication/anonymousAuthentication',$SiteName)
        $Anonymous.SetAttributeValue('enabled',$true)
        # Use the dedicated app pool identity, which already has site read access.
        $Anonymous.SetAttributeValue('userName','')
        $AppHost.GetSection('system.webServer/security/authentication/windowsAuthentication',$SiteName).SetAttributeValue('enabled',$false)
        $Ssl = if ($Origin.Scheme -eq 'https') { 'Ssl' } else { 'None' }
        $AppHost.GetSection('system.webServer/security/access',$SiteName).SetAttributeValue('sslFlags',$Ssl)
        $Manager.CommitChanges()
    } finally { $Manager.Dispose() }

    # Read back the committed restriction before starting the anonymous site.
    $Manager = [Microsoft.Web.Administration.ServerManager]::new()
    try {
        $Section = $Manager.GetApplicationHostConfiguration().GetSection('system.webServer/security/ipSecurity',$SiteName)
        if ([bool]$Section.GetAttributeValue('allowUnlisted') -or [bool]$Section.GetAttributeValue('enableProxyMode')) { throw 'Network restriction verification failed.' }
        $Entries = @($Section.GetCollection())
        if ($Entries.Count -ne 1 -or [string]$Entries[0].GetAttributeValue('ipAddress') -ne $NetworkAddress -or [string]$Entries[0].GetAttributeValue('subnetMask') -ne $NetworkMask -or -not [bool]$Entries[0].GetAttributeValue('allowed')) { throw 'Network allow-rule verification failed.' }
    } finally { $Manager.Dispose() }
    $Hosting | Add-Member -NotePropertyName accessMode -NotePropertyValue 'office-network' -Force
    $Hosting | Add-Member -NotePropertyName officeNetwork -NotePropertyValue $NetworkCidr -Force
    $Hosting | ConvertTo-Json -Depth 5 | Set-Content -LiteralPath $HostingPath -Encoding UTF8
    $Task = Get-ScheduledTask -TaskName $SiteName -ErrorAction Stop
    if ($Task.State -ne 'Running') { Start-ScheduledTask -TaskName $SiteName }
    Start-Website -Name $SiteName
    Write-Host "Direct access enabled for devices on $NetworkCidr. Other source addresses are denied by IIS."
    Write-Host "Open $($Hosting.publicOrigin) - no username or password is required."
    Get-ScheduledTask -TaskName $SiteName | Select-Object TaskName,State
    Write-Host 'The background task remains configured to run after PowerShell closes and at server startup.'
} catch {
    Write-Warning 'Recovery Search was left stopped because setup did not finish. Other IIS sites were not stopped.'
    throw
}

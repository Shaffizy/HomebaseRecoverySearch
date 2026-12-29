# Read-only: shows prerequisites and possible values, without changing the server.
$ErrorActionPreference = 'Continue'
Write-Output 'SERVER'
Get-CimInstance Win32_ComputerSystem | Select-Object Name,Domain,PartOfDomain | Format-Table
Write-Output 'OFFICE NETWORK INTERFACES (confirm the permitted network with IT)'
Get-NetIPAddress -AddressFamily IPv4 | Where-Object { $_.IPAddress -ne '127.0.0.1' } | Select-Object InterfaceAlias,IPAddress,PrefixLength | Format-Table
Write-Output 'VALID CERTIFICATES WITH PRIVATE KEYS (hostname must match the app address)'
Get-ChildItem Cert:\LocalMachine\My | Where-Object { $_.HasPrivateKey -and $_.NotAfter -gt (Get-Date) -and $_.NotBefore -lt (Get-Date) } | Select-Object Subject,DnsNameList,Thumbprint,NotAfter | Format-List
Write-Output 'LOCAL GROUP NAMES (IT must identify the approved officer group)'
Get-LocalGroup | Select-Object Name | Format-Table
Write-Output 'IIS FEATURES'
Get-WindowsFeature Web-Server,Web-Windows-Auth,Web-Url-Auth,Web-Mgmt-Console | Select-Object Name,Installed | Format-Table
if (Get-Module -ListAvailable WebAdministration) {
    Import-Module WebAdministration
    Write-Output 'EXISTING IIS BINDINGS'
    Get-WebBinding | Select-Object protocol,bindingInformation | Format-Table
    Write-Output 'URL REWRITE'
    Get-WebGlobalModule | Where-Object Name -eq 'RewriteModule' | Select-Object Name | Format-Table
    Write-Output 'ARR PROXY'
    try { Get-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Filter 'system.webServer/proxy' -Name enabled }
    catch { Write-Output 'ARR is not installed or could not be inspected.' }
}
Write-Output 'These are candidates, not approved choices. Confirm hostname/DNS, group, certificate and office subnet before running Install-OfficeHosting.ps1.'

#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [string]$ServerIp = '10.10.5.133',
    [ValidateRange(1024,65535)][int]$Port = 8014,
    [string[]]$OfficeSubnet = @('10.10.5.0/24'),
    [string]$OfficerWindowsLogin
)
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
if (Get-ScheduledTask -TaskName HomebaseRecoverySearch -ErrorAction SilentlyContinue) {
    throw 'The background task already exists. Follow the update instructions rather than reinstalling.'
}
Write-Host "Office address: http://${ServerIp}:$Port (HTTP is unencrypted)."
Write-Host 'Windows sign-in is required. Enter the officer Windows account, not a group name.'
while ([string]::IsNullOrWhiteSpace($OfficerWindowsLogin)) {
    $OfficerWindowsLogin = Read-Host 'Officer Windows login (DOMAIN\username) - required'
}
# Resolve the explicitly supplied account before creating any access group.
$OfficerSid = ([System.Security.Principal.NTAccount]::new($OfficerWindowsLogin)).Translate([System.Security.Principal.SecurityIdentifier])
$InstallerSid = [System.Security.Principal.WindowsIdentity]::GetCurrent().User
$GroupName = 'HomebaseRecoveryOfficers'
if (-not (Get-LocalGroup -Name $GroupName -ErrorAction SilentlyContinue)) {
    New-LocalGroup -Name $GroupName -Description 'Officers permitted to use Homebase Recovery Search' | Out-Null
}
foreach ($MemberSid in @($OfficerSid,$InstallerSid)) {
    $ExistingMembers = @(Get-LocalGroupMember -Group $GroupName)
    if ($ExistingMembers.SID.Value -notcontains $MemberSid.Value) {
        Add-LocalGroupMember -Group $GroupName -Member $MemberSid.Value
    }
}
# Keep administrator access for the install test and the named officer for daily use.
& (Join-Path $PSScriptRoot 'Install-OfficeHosting.ps1') `
    -PublicUrl "http://${ServerIp}:$Port" `
    -AllowedWindowsGroup "$env:COMPUTERNAME\$GroupName" `
    -OfficeSubnet $OfficeSubnet `
    -AllowOfficeHttp
if (-not $?) { throw 'Office hosting did not finish. See the preceding error.' }
Write-Host 'Sign in from the officer computer using the Windows account entered above.'

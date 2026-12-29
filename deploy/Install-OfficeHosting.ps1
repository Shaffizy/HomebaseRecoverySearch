#Requires -RunAsAdministrator
[CmdletBinding()]
param(
    [Parameter(Mandatory=$true)][string]$PublicUrl,
    [Parameter(Mandatory=$true)][string]$AllowedWindowsGroup,
    [string]$CertificateThumbprint,
    [Parameter(Mandatory=$true)][string[]]$OfficeSubnet,
    [ValidateRange(1024,65535)][int]$BackendPort = 8013,
    [string]$ApiBaseUrl = 'http://10.10.5.51:4001',
    [switch]$AllowOfficeHttp
)
$ErrorActionPreference = 'Stop'
$ProjectRoot = (Resolve-Path -LiteralPath (Join-Path $PSScriptRoot '..')).Path
$PythonExe = Join-Path $ProjectRoot '.venv\Scripts\python.exe'
$SiteName = 'HomebaseRecoverySearch'
$PrivatePath = Join-Path $ProjectRoot 'private'
$SitePath = Join-Path $ProjectRoot 'deploy\iis-site'
$OfficeUri = [uri]$PublicUrl
if (($OfficeUri.Scheme -ne 'https' -and -not ($AllowOfficeHttp -and $OfficeUri.Scheme -eq 'http')) -or $OfficeUri.AbsolutePath -ne '/' -or $OfficeUri.Query -or $OfficeUri.Fragment -or $OfficeUri.UserInfo) {
    throw 'Use an HTTPS origin only, for example https://recovery.company.internal.'
}
$Address = $null
if ($OfficeUri.Scheme -eq 'http') {
    if (-not [System.Net.IPAddress]::TryParse($OfficeUri.DnsSafeHost, [ref]$Address) -or $Address.AddressFamily -ne 'InterNetwork') { throw 'Office HTTP requires a private IPv4 address.' }
    $Bytes = $Address.GetAddressBytes()
    if (-not ($Bytes[0] -eq 10 -or ($Bytes[0] -eq 172 -and $Bytes[1] -ge 16 -and $Bytes[1] -le 31) -or ($Bytes[0] -eq 192 -and $Bytes[1] -eq 168))) { throw 'Office HTTP requires a private office IPv4 address.' }
    if ($OfficeUri.Port -lt 1024 -or $OfficeUri.Port -eq $BackendPort) { throw 'Use a separate office HTTP port above 1023.' }
    if (-not (Get-NetIPAddress -AddressFamily IPv4 -IPAddress $OfficeUri.DnsSafeHost -ErrorAction SilentlyContinue)) { throw 'The office IP address is not assigned to this server.' }
    if (Get-NetTCPConnection -LocalPort $OfficeUri.Port -State Listen -ErrorAction SilentlyContinue) { throw 'The requested office HTTP port is already in use.' }
} elseif ([System.Net.IPAddress]::TryParse($OfficeUri.DnsSafeHost, [ref]$Address)) {
    throw 'Use an internal DNS hostname with a matching trusted HTTPS certificate, rather than a raw IP.'
}
if (-not $AllowedWindowsGroup.Trim() -or $AllowedWindowsGroup -eq '*') { throw 'An approved Windows group is required.' }
if ($OfficeSubnet -contains 'Any' -or $OfficeSubnet -contains '*' -or $OfficeSubnet -contains '0.0.0.0/0') { throw 'Supply the actual office subnet, not all addresses.' }
foreach ($Network in $OfficeSubnet) {
    $Parts = $Network.Split('/')
    $ParsedAddress = $null
    if ($Parts.Count -gt 2 -or -not [System.Net.IPAddress]::TryParse($Parts[0], [ref]$ParsedAddress)) { throw 'OfficeSubnet must contain IP addresses or CIDR networks.' }
    if ($Parts.Count -eq 2) {
        $Prefix = 0
        $MaximumPrefix = if ($ParsedAddress.AddressFamily -eq 'InterNetwork') { 32 } else { 128 }
        if (-not [int]::TryParse($Parts[1], [ref]$Prefix) -or $Prefix -lt 1 -or $Prefix -gt $MaximumPrefix) { throw 'OfficeSubnet has an invalid or unrestricted prefix.' }
    }
}
if (-not (Test-Path -LiteralPath $PythonExe)) { throw 'Create .venv and install requirements-office.txt first; see deploy/README.md.' }
& $PythonExe -c 'import waitress'
if ($LASTEXITCODE -ne 0) { throw 'Install requirements-office.txt in .venv first.' }
$BasePython = (& $PythonExe -c 'import sys; print(sys.base_prefix)').Trim()
if ($LASTEXITCODE -ne 0 -or -not $BasePython -or -not (Test-Path -LiteralPath (Join-Path $BasePython 'python.exe'))) {
    throw 'The existing virtual environment has no working base Python installation. Recreate .venv first.'
}
$BasePython = (Resolve-Path -LiteralPath $BasePython).Path
if ($BasePython -eq [System.IO.Path]::GetPathRoot($BasePython)) { throw 'The Python runtime must be in its own directory.' }
Import-Module WebAdministration
if (-not (Get-WebGlobalModule | Where-Object Name -eq 'RewriteModule')) { throw 'IIS URL Rewrite is missing. Ask IT to install the official module first.' }
try { $null = Get-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Filter 'system.webServer/proxy' -Name enabled }
catch { throw 'IIS Application Request Routing (ARR) is missing. Ask IT to install it first.' }
foreach ($FeatureName in @('Web-Windows-Auth','Web-Url-Auth')) {
    if (-not (Get-WindowsFeature -Name $FeatureName).Installed) { throw "Install IIS feature $FeatureName first." }
}
if ($OfficeUri.Scheme -eq 'https') {
    if (-not $CertificateThumbprint) { throw 'Supply CertificateThumbprint for HTTPS.' }
    $Certificate = Get-Item -LiteralPath ('Cert:\LocalMachine\My\' + $CertificateThumbprint.Replace(' ',''))
    if (-not $Certificate.HasPrivateKey -or ($Certificate.NotAfter -lt (Get-Date)) -or ($Certificate.NotBefore -gt (Get-Date))) { throw 'Use a current server certificate with its private key.' }
}
# Resolve the group before changing IIS or registering the background task.
$null = ([System.Security.Principal.NTAccount]::new($AllowedWindowsGroup)).Translate([System.Security.Principal.SecurityIdentifier])
if (Get-Website -Name $SiteName -ErrorAction SilentlyContinue) { throw 'The site already exists. Use the update instructions; do not rotate its configuration during an update.' }
if (Get-ScheduledTask -TaskName $SiteName -ErrorAction SilentlyContinue) { throw 'The startup task already exists. Use the update instructions.' }
if (Get-NetTCPConnection -LocalPort $BackendPort -State Listen -ErrorAction SilentlyContinue) { throw "Port $BackendPort is already in use. Choose a free backend port." }

# Reuse the existing runtime, including a per-user installation. Grant only
# runtime read/execute and non-inherited traverse on its parent directories.
# Never grant recursive read access to an administrator's whole profile.
& icacls.exe $BasePython /grant '*S-1-5-19:(OI)(CI)(RX)' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not grant Local Service read/execute access to the Python runtime.' }
$RuntimeParent = [System.IO.Directory]::GetParent($BasePython)
while ($null -ne $RuntimeParent -and $RuntimeParent.Parent -ne $null) {
    & icacls.exe $RuntimeParent.FullName /grant '*S-1-5-19:(X)' | Out-Null
    if ($LASTEXITCODE -ne 0) { throw "Could not grant Local Service traverse access through $($RuntimeParent.FullName)." }
    $RuntimeParent = $RuntimeParent.Parent
}
Write-Host "Using existing Python runtime: $BasePython"

function Set-RestrictedDirectoryAcl([string]$Path, [bool]$ForIis) {
    $Acl = [System.Security.AccessControl.DirectorySecurity]::new()
    $Acl.SetAccessRuleProtection($true,$false)
    foreach ($SidValue in @('S-1-5-18','S-1-5-32-544')) {
        $Sid = [System.Security.Principal.SecurityIdentifier]::new($SidValue)
        $Acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($Sid,'FullControl','ContainerInherit,ObjectInherit','None','Allow'))
    }
    if ($ForIis) {
        $Identity = [System.Security.Principal.NTAccount]::new("IIS AppPool\$SiteName")
        $Rights = 'ReadAndExecute'
    } else {
        $Identity = [System.Security.Principal.SecurityIdentifier]::new('S-1-5-19')
        $Rights = 'Modify'
    }
    $Acl.AddAccessRule([System.Security.AccessControl.FileSystemAccessRule]::new($Identity,$Rights,'ContainerInherit,ObjectInherit','None','Allow'))
    Set-Acl -LiteralPath $Path -AclObject $Acl
}

New-Item -ItemType Directory -Force -Path $PrivatePath | Out-Null
Set-RestrictedDirectoryAcl $PrivatePath $false
$ApiConfigPath = Join-Path $PrivatePath 'fintrak.json'
if (-not (Test-Path -LiteralPath $ApiConfigPath)) {
    $SecureApiKey = Read-Host 'Enter the approved FinTrak API key (stored only on this server)' -AsSecureString
    $ApiKey = [System.Net.NetworkCredential]::new('', $SecureApiKey).Password
    if (-not $ApiKey.Trim()) { throw 'An API key is required.' }
    @{baseUrl=$ApiBaseUrl;apiKey=$ApiKey} | ConvertTo-Json | Set-Content -LiteralPath $ApiConfigPath -Encoding UTF8
    $ApiKey = $null
}
Push-Location $ProjectRoot
try {
    $ConfigArguments = @('-m','backend.office_config','--origin',$PublicUrl,'--windows-group',$AllowedWindowsGroup,'--backend-port',"$BackendPort")
    if ($OfficeUri.Scheme -eq 'http') { $ConfigArguments += '--allow-office-http' }
    & $PythonExe @ConfigArguments
    if ($LASTEXITCODE -ne 0) { throw 'Office configuration generation failed.' }
} finally { Pop-Location }

New-WebAppPool -Name $SiteName | Out-Null
Set-ItemProperty "IIS:\AppPools\$SiteName" -Name managedRuntimeVersion -Value ''
Set-RestrictedDirectoryAcl $SitePath $true
if ($OfficeUri.Scheme -eq 'https') {
    New-Website -Name $SiteName -PhysicalPath $SitePath -ApplicationPool $SiteName -Port $OfficeUri.Port -HostHeader $OfficeUri.DnsSafeHost -Ssl -SslFlags 1 | Out-Null
    $Binding = Get-WebBinding -Name $SiteName -Protocol https
    $Binding.AddSslCertificate($Certificate.Thumbprint,'My')
} else {
    New-Website -Name $SiteName -PhysicalPath $SitePath -ApplicationPool $SiteName -IPAddress $OfficeUri.DnsSafeHost -Port $OfficeUri.Port | Out-Null
}
$SslRequirement = if ($OfficeUri.Scheme -eq 'https') { 'Ssl' } else { 'None' }
Set-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Location $SiteName -Filter 'system.webServer/security/access' -Name sslFlags -Value $SslRequirement
Set-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Filter 'system.webServer/proxy' -Name enabled -Value $true
Set-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Location $SiteName -Filter 'system.webServer/security/authentication/anonymousAuthentication' -Name enabled -Value $false
Set-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Location $SiteName -Filter 'system.webServer/security/authentication/windowsAuthentication' -Name enabled -Value $true
foreach ($Variable in @('HTTP_X_RECOVERY_PROXY_KEY')) {
    Add-WebConfigurationProperty -PSPath 'MACHINE/WEBROOT/APPHOST' -Location $SiteName -Filter 'system.webServer/rewrite/allowedServerVariables' -Name '.' -Value @{name=$Variable}
}
# Do not write account numbers in URL paths/query strings to IIS request logs.
Set-ItemProperty "IIS:\Sites\$SiteName" -Name logFile.logExtFileFlags -Value 'Date,Time,ClientIP,UserName,Method,HttpStatus,HttpSubStatus,Win32Status,TimeTaken'

# The task runs without an interactive login; no PowerShell window is required.
& icacls.exe $ProjectRoot /grant '*S-1-5-19:(OI)(CI)(RX)' | Out-Null
if ($LASTEXITCODE -ne 0) { throw 'Could not grant Local Service read access to this project.' }
$TaskAction = New-ScheduledTaskAction -Execute $PythonExe -Argument '-m backend.office_server' -WorkingDirectory $ProjectRoot
$TaskTrigger = New-ScheduledTaskTrigger -AtStartup
$TaskPrincipal = New-ScheduledTaskPrincipal -UserId 'LOCALSERVICE' -LogonType ServiceAccount
$TaskSettings = New-ScheduledTaskSettingsSet -StartWhenAvailable -ExecutionTimeLimit ([TimeSpan]::Zero) -RestartCount 3 -RestartInterval (New-TimeSpan -Minutes 1) -MultipleInstances IgnoreNew -Hidden
Register-ScheduledTask -TaskName $SiteName -Action $TaskAction -Trigger $TaskTrigger -Principal $TaskPrincipal -Settings $TaskSettings | Out-Null
# Open only the IIS port to the supplied office networks; never open the backend port.
New-NetFirewallRule -DisplayName 'Homebase Recovery Search Office' -Direction Inbound -Protocol TCP -LocalPort $OfficeUri.Port -RemoteAddress $OfficeSubnet -Profile Domain,Private -Action Allow | Out-Null
Start-ScheduledTask -TaskName $SiteName
$HostingConfig = Get-Content -LiteralPath (Join-Path $PrivatePath 'office-hosting.json') -Raw | ConvertFrom-Json
$Ready = $false
for ($Attempt=0; $Attempt -lt 20; $Attempt++) {
    try {
        $Health = Invoke-WebRequest -UseBasicParsing -Uri "http://127.0.0.1:$BackendPort/health" -Headers @{'X-Recovery-Proxy-Key'=$HostingConfig.proxySecret} -TimeoutSec 2
        if ($Health.StatusCode -eq 200) { $Ready=$true; break }
    } catch { Start-Sleep -Milliseconds 500 }
}
if (-not $Ready) { throw 'The background task did not become ready. Check Task Scheduler history and the deployment troubleshooting guide.' }
Write-Host "Backend is running as startup task $SiteName."
Write-Host "Office URL: $($HostingConfig.publicOrigin)"
Write-Host 'Finish verification from an approved office computer, then close PowerShell and test again.'

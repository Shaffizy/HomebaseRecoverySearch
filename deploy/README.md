# Office hosting on Windows Server

**Latest table behavior:** Debit accounts by default, with Credit/All filters.
No balance figure appears in the table; details remain click-only. Pull main
and run `deploy/Enable-ApiMode.ps1` once to refresh the API directory with the new
accountBalance classification. The UI displays its update time; refresh it again
when current positions are required. The saved API key must be valid.

**Latest data choice:** API account table, name/account search and customer/CASA
details only after View details is clicked. On the installed server, pull main
and run `deploy/Enable-ApiMode.ps1` once to prepare the private identifier search
index and restart the task. It needs a valid private API key; failed refreshes
preserve the previous source. No IIS reinstall is needed. Status remains hidden;
detail background colour follows the selected account balance sign.

**Current data source:** Excel import while bank API information is completed.
Transfer the private recovery.sqlite3 contact import into the server private folder,
pull main and run `deploy/Enable-ExcelMode.ps1`. This switches data and restarts
the existing task; it does not reinstall IIS or change network access. See the
main README "Current Excel mode setup" for details.

**Current user choice:** direct access for any device on the office network, with
no login. For the existing site run `deploy/Enable-NetworkAccess.ps1` as
Administrator after pulling main. It uses IIS source-IP restrictions for
10.10.5.0/24 and retains the existing background task. See the main README
section "Current access choice". The Windows-group/HTTPS instructions below
describe alternative setup modes, not a requirement for this chosen workflow.

For the requested IP-based setup, run `deploy/Install-OfficeIpHosting.ps1` as
Administrator on HMB-APPSVR. See the main README section "Office-IP setup requested
for HMB-APPSVR" for the exact commands. This uses office-only HTTP, Windows
authentication and the same persistent Local Service startup task. HTTP traffic
is unencrypted; this option needs no certificate or DNS name. The guide below
describes the alternative HTTPS setup.

This setup keeps Recovery Search running after PowerShell closes, starts it after
server reboot and lets approved office computers use one HTTPS address. It uses:

- IIS with Windows Authentication and an explicitly approved Windows group.
- A dedicated IIS site/app pool, forwarding to loopback Waitress.
- A Windows startup task named HomebaseRecoverySearch, running as Local Service
  whether or not an administrator is logged on. It restarts on failure up to
  three times, one minute apart. A persistent startup task is used, not a Python
  console or a manually started PowerShell process.

No changes have been applied to the company server from this chat. The installer
must be run on that server by its administrator after filling in the actual
hostname, certificate, Windows group and permitted office subnet.

## 1. Have IT confirm these prerequisites

- Windows Server with a working Python installation, Git and an administrator
  account able to install this application. The existing per-user Python can be
  reused; no reinstall is required.
- IIS features: Web Server, Windows Authentication, URL Authorization and the
  management console. For example, in elevated Windows PowerShell 5.1:

  ```powershell
  Install-WindowsFeature Web-Server, Web-Windows-Auth, Web-Url-Auth, Web-Mgmt-Console
  ```

- Microsoft IIS URL Rewrite and Application Request Routing (ARR), installed from
  the official Microsoft distribution approved by IT. The script checks for them;
  it does not download/install arbitrary executables.
- An internal DNS hostname resolving to this server, with a matching trusted HTTPS
  certificate and private key already in Local Computer > Personal. All officer
  computers must trust its issuing CA. Do not bypass certificate errors.
- An existing approved Windows security group containing the recovery officer(s).
  A domain group is suitable; an approved local server group may also be used.
  IIS Windows Authentication checks users before any customer data is returned.
- The actual office IP subnet(s) allowed to connect, and connectivity from the
  server to the approved FinTrak API. Obtain any network-firewall allowance from IT.

Browser Windows sign-in may occur automatically for domain computers on the
intranet. Otherwise the browser will request the company Windows credentials.
There is no extra officer-name field in the app.

## 2. Pull the application and install its office dependency

In an elevated **Windows PowerShell 5.1** window on the company server:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
# Only if .venv does not already exist:
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-office.txt
```

Use the approved deployment folder if it differs. The installer detects the base
Python used by .venv and grants Local Service read/execute access to that runtime.
For a per-user installation, it grants non-inherited traverse access on parent
directories, not recursive read access to the user's profile. It preserves existing
ACL entries and does not grant runtime write access. Keep that Python installation
and profile on the server: uninstalling Python or removing the profile breaks the
background task. Encrypted/private runtime files or explicit deny permissions may
still prevent startup; the protected health check verifies actual task startup.
Permission reference: [Microsoft icacls](https://learn.microsoft.com/en-us/windows-server/administration/windows-commands/icacls).

## 3. Run the installer with the real company values

The following values are **examples**. Replace all of them with the hostname,
group, certificate thumbprint and office network confirmed by IT:

```powershell
.\deploy\Install-OfficeHosting.ps1 `
  -PublicUrl 'https://recovery.company.internal' `
  -AllowedWindowsGroup 'COMPANY\RecoveryOfficers' `
  -CertificateThumbprint 'REPLACE_WITH_SERVER_CERTIFICATE_THUMBPRINT' `
  -OfficeSubnet '10.10.5.0/24'
```

If organizational PowerShell policy requires signed scripts, have IT sign/approve
this script. Do not disable the organization's execution policy.

The installer prompts privately for the FinTrak API key only if the server does
not already have private/fintrak.json. It generates an independent proxy secret,
keeps secrets out of Git, restricts private folder access to administrators,
SYSTEM and Local Service, and restricts the generated IIS site configuration to
administrators, SYSTEM and its dedicated app-pool identity.

It creates only the HomebaseRecoverySearch site, app pool, startup task and an
HTTPS firewall allowance limited to the supplied office networks. ARR proxying
is enabled at the IIS server level; other existing sites are not edited. The
installer refuses to replace an existing site/task of the same name. Use the
update procedure for subsequent code changes.

The backend defaults to 127.0.0.1:8013 (customizable using -BackendPort). That port
is not opened in the firewall. IIS is the only network entry point. The backend
requires the generated proxy secret on every office-mode request and accepts
POST requests only from the configured HTTPS origin. Windows Authentication and
group authorization are enforced by IIS; the secret is not a browser credential.
IIS access logs omit URL/query fields so they do not record account numbers.

Wait for the installer to report that the backend is ready. It then prints the
actual office URL. Keep the private/office-hosting.json file and generated
 deploy/iis-site/web.config together: they contain matching proxy secrets.
Do not rerun the configuration generator on an installed site during updates.

## 4. Verify before handing the URL to officers

1. On the server, run `Get-ScheduledTask -TaskName HomebaseRecoverySearch` and
   confirm its state is Running.
2. From a computer in the approved group, open the actual HTTPS URL. Confirm the
   certificate is trusted, account lookup works and the Comments page opens.
3. Confirm an unapproved/unauthenticated Windows user cannot access the site.
4. Close PowerShell and sign out of the administrator session. Test the office URL
   again from the officer's computer. The background task should remain running.
5. Reboot the server during an approved maintenance window; confirm the task starts
   and the same URL works without an administrator logging in.
6. Confirm port 8013 is not accessible from another office computer. It is intended
   for loopback traffic only.

This IIS, AD-group, certificate, firewall and reboot verification requires the
actual company server; it has not been performed from the development computer.

## Stop, start, update and back up

```powershell
Get-ScheduledTask -TaskName HomebaseRecoverySearch
Stop-ScheduledTask -TaskName HomebaseRecoverySearch
Start-ScheduledTask -TaskName HomebaseRecoverySearch
```

For a code update, use an approved maintenance window, stop the task, then:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
Stop-ScheduledTask -TaskName HomebaseRecoverySearch
git pull --ff-only origin main
.\.venv\Scripts\python -m pip install -r requirements-office.txt
Start-ScheduledTask -TaskName HomebaseRecoverySearch
```

Back up private/activity.sqlite3 after stopping the task (or use SQLite's online
backup mechanism). Keep API/proxy configuration backups in an approved restricted
location, never GitHub. Starting a fresh checkout without the activity database
starts with no saved comments. All officer PCs use the server's one activity DB.

## Troubleshooting

- Task stops immediately: check Task Scheduler's Last Run Result/history. In a
  maintenance window, stop the task and run `.\.venv\Scripts\python -m backend.office_server`
  from this folder to see startup errors. After diagnosis, stop the console and
  restart the task. Do not leave two backend instances on the same port.
- Site returns 502: check that the task is Running and the configured backend port
  is free and matches the IIS rewrite rule. Do not open the backend to the network.
- Site returns 401/403: check Windows group membership, enabled Windows
  Authentication, disabled Anonymous Authentication and the matching private proxy
  secret. Group changes may require a new Windows sign-in.
- Site returns 500.19 with 0x80070021 highlighting security/access: run
  `git pull --ff-only origin main`, then `./deploy/Repair-OfficeHosting.ps1` in
  Administrator PowerShell. This moves SSL flags to site-scoped server configuration
  without unlocking sections globally. For other 500.19 sources, inspect the
  highlighted section and verify IIS modules/delegation first.
- Browser warns about the certificate: have IT correct trust/hostname/expiry.
- Account search is unavailable: check the server's API connectivity and its
  private FinTrak configuration. The name-search API limitation remains.

## Verification performed in development

- Seven new automated tests verify the office policy denies direct/untrusted requests,
  checks origins/hosts, serves the UI/API through the WSGI adapter, blocks private
  paths and generates group-restricted IIS configuration without printing secrets.
- A real local Waitress 3.0.2 HTTP smoke test passed for protected health, frontend,
  blank API-only search and private-file rejection. It used fictional proxy
  credentials on a temporary loopback port.
- The PowerShell installer was parsed successfully without executing it.
- Company IIS/AD installation, server reboot and access from a second computer
  remain required onsite checks. The installer is prepared, not a claim of a
  completed remote company-server deployment.

References: [Waitress usage](https://docs.pylonsproject.org/projects/waitress/en/stable/usage.html),
[Windows background task principals](https://learn.microsoft.com/powershell/module/scheduledtasks/new-scheduledtaskprincipal),
[IIS authorization rules](https://learn.microsoft.com/en-us/iis/configuration/system.webserver/security/authorization/add).

## If the installer rejected an empty PublicUrl

Pressing Enter at every Read-Host prompt supplies empty strings. That call stops
before installation. Obtain the actual values; do not rerun with blanks. To inspect
existing server settings without changing them, run in Administrator PowerShell:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Get-OfficeHostingInfo.ps1
```

The output lists candidates, not approved selections. Confirm the new app hostname
and DNS, certificate coverage/trust, officer security group and permitted office
subnet. A certificate or hostname used by another site may not cover this new app.
Domain membership alone does not supply these choices. If no suitable certificate,
group or DNS entry exists, IT must provision them before the installer can complete.

Optional contact supplementation: transfer private/contact-supplements.json privately
or generate it from the approved workbook as documented in the main README. It is
not on GitHub. Never replace the live account list with the spreadsheet database.

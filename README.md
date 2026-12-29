# Homebase Recovery Search

Account-number lookup for Homebase recovery officers, using the approved FinTrak
read API. Enter the full account number, including leading zeros, to view customer
contact details. The application opens with a paginated live account table.

## Implemented

- Live exact account lookup through the Python backend; no API key in the browser.
- The opening table reads /api/fintrak/accounts with server-side pagination (25
  accounts per page). Clear restores the live list. No spreadsheet data is used.
- Details also read the repaired CASA customer-account endpoint, matching both
  account number and customer code, to show account product, balance and currency.
  Account balance is not labelled as an outstanding loan amount.
- Customer name, account/customer code, phones, emails, residence and employer details.
- Search as you type, loading/no-match/error states, and missing-information warnings.
- Borrower comments on a separate page, with saved dates/times shown in Lagos time.
- Sidebar comments navigation and a detail popup that closes on outside clicks.
- API-only mode by default. Spreadsheet records are disabled and not shipped.

The API does not supply a verified debt status: live results show Not provided.
The account-list endpoint supplies names and account/customer identifiers; it does
not yet support searching by name. Account search remains exact and preserves
leading zeros. All customer lookups are read-only; comments
are stored locally and are not sent to the bank API.

## Stack

Python 3.12, HTML/CSS/JavaScript and a private SQLite activity database. Local
preview uses the standard-library server; the prepared office deployment uses
Waitress behind IIS with Windows Authentication. openpyxl is used only by the retained optional spreadsheet
importer. The optional MSSQL adapter is not required for the current API workflow.

## Run locally or preview on the company server

From PowerShell in the checked-out project folder:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
$env:RECOVERY_SOURCE = 'api'
$env:RECOVERY_API_BASE_URL = 'http://10.10.5.51:4001'
$env:RECOVERY_API_KEY = Read-Host 'Enter the approved FinTrak API key'
.\.venv\Scripts\python -m backend.server
```

Open http://127.0.0.1:8012 on that same computer. Stop the terminal server with
Ctrl+C. The host must be able to reach the approved internal API. If the API moves,
set RECOVERY_API_BASE_URL to its verified base URL before starting the backend.
Use the bank's approved private configuration/secret mechanism for a service.

Alternatively, provide a private/fintrak.json file on the server (not GitHub):

```json
{
  "baseUrl": "http://10.10.5.51:4001",
  "apiKey": "REPLACE_WITH_THE_APPROVED_KEY"
}
```

Process environment variables override this file. .env.example describes the
options, but the app does not automatically read .env files. No spreadsheet or
recovery.sqlite3 import is needed for API-only mode.

## Office access and automatic background startup

Use the prepared [Windows office hosting guide](deploy/README.md) and
`deploy/Install-OfficeHosting.ps1` on the company server. The setup uses IIS HTTPS
and Windows group access, with a loopback Waitress backend started automatically
by Windows Task Scheduler. It runs as Local Service even after PowerShell closes
or the administrator signs out, and is triggered again after a server reboot.
The installer reuses the existing .venv and its base Python, including Python in
an administrator's profile. It grants runtime read/execute and parent-directory
traverse permissions to Local Service; another Python installation is not needed.
The existing Python installation must remain in place.

The backend remains private to the server. Office computers use the configured
HTTPS site; they do not connect to the backend port. The installer creates a
separate site/app pool/task, validates prerequisites, configures a restricted
firewall allowance and generates private proxy configuration. It requires the
real internal hostname, approved Windows group, trusted server certificate and
office subnet(s). These company values have not yet been supplied in this chat.

The existing local preview command still listens at 127.0.0.1:8012. Office mode
uses 127.0.0.1:8013 by default, requires its generated private configuration and
rejects requests without the proxy secret. Do not just change the development
server to 0.0.0.0. No company IIS site, startup task, certificate or firewall has
been changed remotely; the administrator must run and verify the prepared setup
on the actual company server.

## Private data and backups

- private/, .env files, spreadsheets, databases, logs and virtual environments are
  excluded from Git. The API key and customer data are not included in this repository.
- Comments are created in private/activity.sqlite3 on the machine running the app.
  Back up that file privately to preserve history. A fresh checkout starts with no
  comments. Transfer existing comment history only through an approved private channel.
- API comments use a stable customer-code namespace. Legacy spreadsheet comments
  are not automatically merged into API identities.
- Responses expose only the approved contact fields. Unrelated identity/biometric
  fields returned upstream are filtered out before responding to the browser.

## Verification

Run the isolated tests (no API key, bank records or server required):

```powershell
.\.venv\Scripts\python -m unittest discover -s backend -t . -v
```

The suite covers API request construction and sanitized errors, account lookup,
leading zeros, field filtering, caching, identity handling, comments persistence,
pagination and retained local-repository behavior. Two optional live checks are
skipped by default. For live local-server checks, the retained latency check also
requires the separately held legacy database; do not enable that flag on a fresh
API-only checkout.

The existing app was checked through the browser for account lookup, populated
contact details, comments navigation, Clear and the API-only search screen. The opening screen now lists live accounts.
See docs/PROJECT_HISTORY.md for prior implementation decisions and checks.

## Next unfinished work

Install and verify the prepared IIS Windows-authenticated site and persistent
startup task on the actual company server, including a second-PC access test and
a reboot test. Configure the real Windows group, hostname, trusted certificate
and office network in the installer. A name-search API parameter is needed before
implementing live name search. The optional MSSQL path remains unverified against a live server.

Office-hosting verification: 29 automated tests discovered, 27 passed and two
optional live-local checks skipped. Seven new tests cover host/origin restrictions,
proxy enforcement, WSGI routing and private IIS configuration generation. A real
Waitress 3.0.2 local HTTP smoke test passed. The PowerShell installer was syntax
checked but not executed against IIS/Task Scheduler. Actual office sign-in, group
authorization, DNS/TLS, firewall scope, sign-out persistence and reboot startup
remain onsite verification steps; see deploy/README.md.

Existing-runtime/CASA update verification: 30 tests discovered, 28 passed and two
optional checks skipped. The PowerShell installer parses successfully. A live
request through the WSGI borrower-details endpoint returned HTTP 200 with CASA
product/balance fields and filtered unrelated upstream fields. The current CASA
documentation still requires customerCode; account listing now uses the separate
/api/fintrak/accounts endpoint. Runtime ACL changes, IIS access and startup after sign-out/reboot
still require verification on HMB-APPSVR; no server settings were changed locally.

Account-list verification: 32 tests discovered, 30 passed, two optional checks
skipped. Live /accounts returned 25 rows and totalCount 5260. Browser checks
passed for the opening live table, page 2, exact account lookup, CASA details and
Clear restoring page 1. Unnamed rows are omitted; totals and pagination reflect
the upstream account total, so a page may contain fewer visible rows. Names are
not used as identifiers. Only approved list fields reach the browser.

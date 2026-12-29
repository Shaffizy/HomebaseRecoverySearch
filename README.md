# Homebase Recovery Search

Account-number lookup for Homebase recovery officers, using the approved FinTrak
read API. Enter the full account number, including leading zeros, to view customer
contact details. The application starts with an empty search screen.

## Implemented

- Live exact account lookup through the Python backend; no API key in the browser.
- Customer name, account/customer code, phones, emails, residence and employer details.
- Search as you type, loading/no-match/error states, and missing-information warnings.
- Borrower comments on a separate page, with saved dates/times shown in Lagos time.
- Sidebar comments navigation and a detail popup that closes on outside clicks.
- API-only mode by default. Spreadsheet records are disabled and not shipped.

The API does not supply a verified debt status: live results show Not provided.
It currently has no all-account listing or name-search endpoint, so the initial
screen cannot display all accounts. All customer lookups are read-only; comments
are stored locally and are not sent to the bank API.

## Stack

Python 3.12, standard-library HTTP server, HTML/CSS/JavaScript and a private SQLite
activity database. openpyxl is used only by the retained optional spreadsheet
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

## Company-server handoff

The current server deliberately binds to 127.0.0.1:8012 and accepts only localhost
Host values. Running it on the company server supports a preview on that server;
it does not yet publish a site to other office computers. The standard-library
server, authentication and shared hosting configuration need a separate deployment
step before shared bank use. Do not simply open a firewall port or change the bind
address to publish it. See docs/INTEGRATION.md for the API contract and remaining
hosting work. No company-server deployment has been performed by this GitHub push.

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
contact details, comments navigation, Clear and an empty API-only opening screen.
See docs/PROJECT_HISTORY.md for prior implementation decisions and checks.

## Next unfinished work

Add approved authentication/authorization, production service hosting and a
reverse-proxy/HTTPS configuration for the company server. A paginated API account
list/search endpoint is needed before implementing automatic all-account display
or live name search. The optional MSSQL path remains unverified against a live server.

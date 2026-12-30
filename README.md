# Homebase Recovery Search

Current workflow: the API account list supplies a private searchable directory.
The table opens on Debit accounts by default, ordered highest debt first, with Credit and All filters, and
shows Debit/Credit labels and formatted balance figures. Search works by name or
account number within the selected filter. Customer/CASA details load only on
View details; negative balances tint that dialog red, zero/positive green, and
missing/invalid balances remain neutral. The table shows the directory update time.
The Excel import remains available as an alternative mode.

## Retained API capabilities (optional mode)

- Live exact account lookup through the Python backend; no API key in the browser.
- The opening table reads /api/fintrak/accounts with server-side pagination (25
  accounts per page). Clear restores the live list. Spreadsheet rows never populate the list.
- Details also read the repaired CASA customer-account endpoint, matching both
  account number and customer code, to show account product, balance and currency.
  Account balance is not labelled as an outstanding loan amount.
- Customer name, account/customer code, phones, emails, residence and employer details.
- Search as you type, loading/no-match/error states, and missing-information warnings.
- Borrower comments on a separate page, with saved dates/times shown in Lagos time.
- Sidebar comments navigation and a detail popup that closes on outside clicks.
- API account list by default. An optional private Excel contact supplement fills
  missing contact details only; spreadsheet records and contact files are not shipped.

The API does not supply a verified debt status: live results show Not provided.
The account-list endpoint supplies names and account/customer identifiers; it does
not yet support searching by name. Account search remains exact and preserves
leading zeros. All customer lookups are read-only; comments
are stored locally and are not sent to the bank API.

## Stack

Python 3.12, HTML/CSS/JavaScript and a private SQLite activity database. Local
preview uses the standard-library server; the prepared office deployment uses
Waitress behind IIS. The current requested access mode is direct access for the
office network; the original Windows Authentication mode remains an alternative. openpyxl is used by the optional private spreadsheet contact importer. The optional MSSQL adapter is not required for the current API workflow.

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
`deploy/Install-OfficeHosting.ps1` on the company server. The setup uses IIS with Windows group access (HTTPS by default, or the explicitly
selected office-IP HTTP option), with a loopback Waitress backend started automatically
by Windows Task Scheduler. It runs as Local Service even after PowerShell closes
or the administrator signs out, and is triggered again after a server reboot.
The installer reuses the existing .venv and its base Python, including Python in
an administrator's profile. It grants runtime read/execute and parent-directory
traverse permissions to Local Service; another Python installation is not needed.
The existing Python installation must remain in place.

The backend remains private to the server. Office computers use the configured
IIS site; they do not connect to the backend port. The installer creates a
separate site/app pool/task, validates prerequisites, configures a restricted
firewall allowance and generates private proxy configuration. For HTTPS, supply an internal hostname, approved Windows group, trusted server
certificate and office subnet(s). For the requested office-IP deployment, use
deploy/Install-OfficeIpHosting.ps1: it uses 10.10.5.133:8014 and the observed
10.10.5.0/24 office network, asks for the officer Windows login and creates a
dedicated local access group. No certificate or DNS setup is required for HTTP.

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

## Fill missing contact details from Excel

API values take precedence. Optional private/contact-supplements.json fills only
blank home/mobile phone, email, residence and employer fields. It never changes
account identifiers, financial values or status, and never writes to the bank API.
The UI labels supplemented details as matched by full name and requiring verification.
Names are matched by case-insensitive full text with whitespace normalized; no fuzzy
matching, reordered words or punctuation stripping. A name must appear once in the
Excel import and correspond to one distinct API customer code. Multiple accounts
for the same code are permitted. Duplicate/ambiguous names are excluded. Saved
supplements are keyed by customer code and also require the current API name to
match. Name-based linkage is not independently verified identity; confirm contact
information before using it. The supplement file remains private and ignored by Git.

With the private API configuration already on the server, generate from the original
approved workbook (the command requires its actual path):

```powershell
.\.venv\Scripts\python.exe -m backend.supplements --workbook 'C:\ApprovedData\customer info.xlsx'
```

Alternatively reuse this project's retained prior import:

```powershell
.\.venv\Scripts\python.exe -m backend.supplements --database private/recovery.sqlite3
```

Only run the database option if that private import exists on that server. A fresh
Git checkout contains neither the workbook, import database nor supplement file.
Transfer the generated private/contact-supplements.json through the approved private
channel to the same relative location on the server. Restart the background task
(or local preview) to clear cached details. Do not upload customer data to GitHub.
Re-run matching after importing a newer workbook or material API name/code changes.
A failed API pagination check cancels generation without replacing the old file.

Verification: the retained 4,344-row import produced 1,211 customer supplements,
with 8 ambiguous-name groups skipped. The original workbook was unavailable at its
previous Downloads path, so no workbook was modified. Server setup previously
stopped at empty mandatory parameters; no office site/task was installed by that
failed call. Run deploy/Get-OfficeHostingInfo.ps1 to inspect existing IIS bindings,
certificates, features and network settings before supplying actual deployment values.

Supplement verification: 35 tests discovered, 33 passed, two optional checks skipped.
Tests cover duplicate names, multiple accounts for one code, changed names/codes,
API-value preservation, allowed fields and incomplete pagination. In 15 live matched
customer samples the API already supplied the Excel contact fields, so none were
overwritten. The diagnostic PowerShell script passed syntax validation; actual
HMB-APPSVR prerequisites and hosting remain unverified.

## Office-IP setup requested for HMB-APPSVR

In Administrator Windows PowerShell on the company server:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\.venv\Scripts\python.exe -m pip install -r requirements-office.txt
.\deploy\Install-OfficeIpHosting.ps1
```

Enter the officer's existing Windows login as DOMAIN\username (not a blank or a
new password), then the approved API key if prompted. The wrapper validates that
account, creates/uses the local HomebaseRecoveryOfficers group and adds the named
officer and the deploying administrator for verification. It invokes the existing
installer with explicit office HTTP opt-in. Defaults are server 10.10.5.133, IIS
port 8014, office subnet 10.10.5.0/24 and loopback backend 8013. It checks that the
server owns the IP and both ports are free. It leaves existing Expenses bindings
and Python installation in place. Runtime access uses the existing per-user Python.

Office computers open http://10.10.5.133:8014 and sign in with an allowed Windows
account if prompted. HTTP does not encrypt the customer data in transit. Use this
only on the office network; HTTPS remains available with the original installer.
Anonymous access remains disabled, local-group authorization remains enforced,
and the backend proxy key stays server-side. Firewall allowance is scoped to the
specified office network. Existing broader firewall rules are not removed; review
network reachability from outside the approved network during onsite verification.
The startup task runs as Local Service after closing PowerShell/signing out and
is triggered on reboot. Confirm access from an officer PC, close PowerShell and
check again. Test a reboot in a maintenance window. To add another authorized
officer later, add their Windows account to the local HomebaseRecoveryOfficers group.

Verification: 37 tests discovered, 35 passed and two optional checks skipped.
Tests cover explicit private-IP HTTP opt-in, rejecting public IPs/DNS/loopback,
proxy/Origin enforcement, config round trip and preserved group authorization.
Both installer scripts parse successfully. No IIS installation, group creation,
firewall change or scheduled task was executed on the development PC. Actual
Windows sign-in, office network access and startup after sign-out/reboot remain
onsite checks. After installation, use the update procedure instead of reinstalling.

Office-IP installer correction: shortened the local group description to 31 characters (within the server's 48-character limit). PowerShell parsing and length validation passed. The failed onsite run stopped at group creation, before installing the IIS site or startup task; pull the fix and rerun the same installer command. Onsite completion remains pending.

## Repair IIS 500.19 / 0x80070021 at security/access

The first installed web.config included access/sslFlags, which HMB-APPSVR locks
against site-level delegation. New installations set sslFlags in the site's
ApplicationHost.config location instead. On an existing installation run:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Repair-OfficeHosting.ps1
```

The repair validates the existing site's project path, privately backs up the old
web.config, removes only its access element, and sets sslFlags for this site at
server configuration level. It preserves group authorization, proxy secret,
origin and backend port, and does not unlock sections globally or reset IIS.
It starts an existing stopped background task and reports if installation never
created that task. Refresh the office URL after repair. Existing app bindings and
customer/comment data are not regenerated.

Verification: 37 tests discovered, 35 passed and two skipped. Generated HTTP and
HTTPS configurations omit the locked access element while keeping group rules.
Installer and repair scripts passed PowerShell syntax checks. The actual IIS
repair must still be executed and verified on HMB-APPSVR.
Reference: [Microsoft IIS access configuration](https://learn.microsoft.com/en-us/iis/configuration/system.webserver/security/access).

## Current access choice: anyone on the office network, no login

The user explicitly selected no Windows/app login for any device on the office
network. On the already installed HMB-APPSVR site, run in Administrator PowerShell:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-NetworkAccess.ps1
```

This command requires the existing 10.10.5.133:8014 site. It installs IIS
Web-IP-Security if needed, stops only Recovery Search during the transition,
privately backs up its two configuration files, and configures site-scoped
ApplicationHost.config IP restrictions to allow 10.10.5.0/255.255.255.0 only and
deny unlisted source addresses. Forwarded IP headers and DNS lookups are not used
for access decisions. It verifies the committed IP rule before starting the site.
Anonymous authentication uses the existing dedicated app-pool identity; Windows
authentication and Windows-group URL authorization are replaced by an anonymous
allow rule for this site only. It leaves the backend loopback/proxy-secret policy,
private API configuration, activity DB and startup task in place. On configuration
failure the site stays stopped. A feature installation requiring reboot stops the
command before changing access; schedule the reboot and run it again afterward.

Every device whose connection arrives from the permitted subnet can read customer
records and write comments without individual identity. This includes phones and
shared computers; it does not establish company-device ownership. Do not publish
or forward this site through an external/guest proxy that shares an allowed source
address. HTTP remains unencrypted. For additional office VLANs, have IT confirm
those subnets before changing the allowlist. Devices outside the allowed subnet
must be denied (normally HTTP 403.6). Verify this from a permitted device and an
unpermitted network before considering deployment complete. The background task
continues after closing PowerShell and is triggered at server startup.

The conversion script passed PowerShell syntax checks. IIS rule/authentication
changes require onsite execution and access tests; they were not run on this PC.
Reference: [Microsoft IIS IP restrictions](https://learn.microsoft.com/en-us/iis/configuration/system.webserver/security/ipsecurity/).

Missing-info check: the API and retained Excel match for the account shown in the
latest screenshot both lacked phone/address/employer fields; the matching Excel
record had only email available. The app cannot fill fields absent from both
sources. This check did not overwrite the API or alter the workbook/import.

## Combining details from API lookups

View details uses accountLookup(accountNumber), validates the customer code, and
reads customers/{code} plus casa?customerCode={code}. Only the exact CASA account
and matching customer are merged. Equivalent approved contact fields now fall
back across all three responses, with customer contact values taking priority,
then accountLookup, then CASA. NULL, N/A, Not supplied and Not provided are treated
as missing. CASA product/balance/currency fall back to accountLookup when absent;
zero balances are retained. The optional Excel supplement is applied last.
Work phone, contact address, correspondence address and registered office appear
when provided, under separate labels; mailing/business addresses are not inferred
to be the residence. Unrelated identity and biometric fields remain excluded.
The details response includes source labels for supplied API fields.

Verification: 39 tests discovered, 37 passed and two optional checks skipped.
New tests cover cross-endpoint fallback, placeholder values, zero balances,
field filtering and keeping address types distinct. JavaScript syntax passed.
A live WSGI request for the screenshot account returned HTTP 200 using customer
and CASA fields; its phone, residential address and employer fields were still
missing in all three upstream responses. No missing values were fabricated.
After pulling this update on the office server, restart the existing
HomebaseRecoverySearch scheduled task to load the Python changes and clear caches.

## Check details for each account on the table page

The account list now checks each displayed account through accountLookup, confirms
its customer code, and reads all three customer detail sources: customers/{cCode},
customers/{cCode}/summary and casa?customerCode={cCode}. The summary's CMPhone
spelling is mapped alongside CMphone. Each response must match the requested
customer; CASA data must also match the exact account. Only approved contact and
account fields are retained in the customer-response cache or returned to the UI;
date of birth and identity/biometric fields are not used.

The backend enriches only the requested page with up to four concurrent account
lookups. Detail cache lifetime is 30 seconds; customer-scoped responses are reused
for 120 seconds across that customer's accounts, with bounded caches and fixed
account/customer locks. View details uses the enriched cache. Missing fields are
flagged in the borrower cell. Upstream failures keep the table row visible with
Details unavailable, rather than presenting a failed lookup as a confirmed blank.
The app does not bulk-download all 5,260 detail records in the background. API rate
limits/outages can still delay a page or mark individual rows unavailable.

Verification: 41 tests discovered, 39 passed, two optional checks skipped. New
checks cover the encoded summary URL, summary-only contact fields and CMPhone,
summary identity conflicts, per-row enrichment, failure flags and cache reuse.
JavaScript syntax passed. A live first-page request checked all 25 accounts with
no unavailable rows in about 4.8 seconds. Browser verification confirmed the
incomplete flags and View details. The summary for the previously shown account
also lacked phone/residence values, so adding this source does not invent them.
Pull main and restart the HomebaseRecoverySearch scheduled task on HMB-APPSVR;
office installation/access verification remains onsite work.

## API rate-limit/loading correction (current behavior)

The initial eager page enrichment exhausted FinTrak's request allowance and caused
HTTP 429 responses. Listing now fetches only the account page on the request path;
it does not wait for per-row detail calls. A single bounded daemon queue checks
page accounts in the background, deduplicates pending accounts and waits 16 seconds
between account checks. Interactive View details remains available separately.
Cached details live for five minutes; customer responses remain cached for two
minutes. Up to 16 account pages are cached for two minutes, with a labelled cached
page fallback up to 15 minutes old if upstream requests fail. Caches are memory-only
and clear on restart; no cache can provide a previously unseen page during an outage.

On HTTP 429, the transport shares a process-wide cooldown using Retry-After or
RateLimit-Reset (otherwise 15 minutes). Requests during that cooldown fail locally
without repeatedly calling the API. The UI displays a wait estimate instead of a
generic failure. There is no automatic browser retry loop. A background check pauses
during the cooldown. Refresh after the displayed interval; restarting the app does
not reset FinTrak's server-side limit. Other apps using the same API/key can still
consume shared capacity. The queue is bounded to 128 pending accounts.

Verification: 44 tests discovered, 42 passed and two optional checks skipped.
Tests cover nonblocking page listing, completed-detail cache use, page fallback,
bounded/deduplicated background scheduling and suppression of repeated upstream
calls during 429 cooldown. JavaScript syntax passed. Local health returned HTTP 200;
the live API returned 429. Browser verification showed the specific rate-limit
message with approximately five minutes remaining rather than a blank result.
A successful fresh bank response cannot be verified until that allowance resets.
Pull main and restart the existing scheduled task once to load this correction;
then let the indicated API cooldown expire before retrying.

Network-access installer correction: load Microsoft.Web.Administration.dll by its
explicit IIS path under %windir%/System32/inetsrv instead of resolving it by assembly
name. Require 64-bit PowerShell and verify the library can instantiate ServerManager
before stopping the site or modifying files. The failed onsite run left Recovery
Search stopped; pulling this correction and rerunning Enable-NetworkAccess.ps1
continues the conversion without reinstalling or changing the API/proxy secret.
PowerShell syntax validation passed; actual IIS execution remains an onsite check.

## Current Excel mode setup

The supplied workbook is no longer at its former Downloads path; the existing
private/recovery.sqlite3 import from that workbook remains available. No new
workbook was created or modified. The import has 4,344 records and no account
numbers. Table pagination, name search, contact details, In debt labels,
missing-information flags and Excel-record comments use the local SQLite adapter.
API-specific product/balance/currency fields are not shown for Excel records.

Transfer private/recovery.sqlite3 through the approved private channel to
C:\Apps\HomebaseRecoverySearch\private\recovery.sqlite3 on HMB-APPSVR. It contains
customer data and is deliberately excluded from GitHub. It is the contact import,
not private/activity.sqlite3: do not replace the server's comment database.
Then in Administrator PowerShell:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-ExcelMode.ps1
```

The script validates the import read-only before selecting it in the ignored
private/data-source.json and restarting the existing startup task. The source file
is authoritative over RECOVERY_SOURCE environment settings. SQLite mode never wraps
the local repository with live lookups, even if RECOVERY_LIVE_ACCOUNTS=1 remains in
the environment. Office startup no longer forces API mode. Restart stops any old
API-prefetch daemon. Existing IIS/network access settings, API credentials and
private/activity.sqlite3 remain unchanged. Keep the server's comment DB backed up.
API-customer comments remain saved under their existing customer-code identities;
they are not automatically linked to imported names. Existing Excel-record comment
identities remain unchanged. Fields absent in the import still show Not supplied.

For local preview, select the same source then restart python -m backend.server:

```powershell
python -m backend.data_source sqlite
```

When API information is ready, select api with the same module and restart the
startup task. This retains both data sources and comments without rebuilding IIS.

Verification: 47 tests discovered, 45 passed and two optional checks skipped.
Source-selection tests cover private config priority, preserving comments,
validation-before-switch and preventing implicit API wrapping. JavaScript and
PowerShell syntax checks passed. An HTTP/WSGI list returned 25 of 4,344 spreadsheet
records with zero API factory calls. Browser checks confirmed name search, contact
details, missing flags, In debt status and Clear restoring the imported table.
Next onsite step: privately transfer the import, pull main, run Enable-ExcelMode.ps1
and verify on a second office computer. The development preview is already in
Excel mode; the company server has not been switched remotely.

## Excel cleanup and debt-status correction (latest)

Four user-identified address entries in the borrower-name column are now excluded
from results, totals, search and direct detail access. The underlying 4,344 imported
rows remain intact; the private borrower_exclusions table records ID, original name
and reason for review. Matching the saved name as well as ID prevents an exclusion
from silently applying to a different person after a future row-based reimport.
There are 4,340 visible records. Exclusions travel with the privately transferred
recovery.sqlite3; no customer names/IDs or exclusion list are committed to GitHub.

The earlier fixed In debt label is removed from local records. Excel contact data
has no verified loan balance or debt status, so the current label is Not verified
with a neutral style. View details shows the same status. All five documented
FinTrak GET endpoints were checked: customer record, customer summary, CASA,
accountLookup and account listing. None documents a loan/arrears/outstanding-debt
endpoint. CASA contains savings accounts; its Balance field is not treated as
verified loan debt. Automatic In debt / No debt matching remains unfinished until
IT provides a loan-outstanding field/endpoint, confirms its meaning and supplies
reliable account/customer identifiers for matching the Excel records. Name-only
contact supplements are not used to make debt classifications.

Latest verification: 49 tests discovered, 47 passed and two optional checks skipped.
Additional tests cover reversible exclusions across count/search/detail queries,
name-change safeguards and preventing imported contacts from implying debt.
Local backend returns 4,340 visible borrowers with Not verified statuses. Previous
browser checks verified Excel list/name search/details; final browser verification after restarting confirmed 4,340 records and neutral
Not verified statuses on all 25 visible rows. Next onsite step remains the private
contact-import transfer plus Enable-ExcelMode.ps1; no company-server data source
has been changed remotely.

Latest UI change: removed the Status table column and Debt status row from View details at the user's request. Contact completeness flags remain. JavaScript syntax passed; browser verification confirmed Borrower, Account number and Actions headers with three cells per row. This static frontend update needs a git pull and browser refresh on the server; no task restart is required.

## Current setup: API table, searchable identifiers, details only on click

The user selected API account-list rows for the table and CASA/account lookup when
View details is clicked, keeping name/account search. All background detail queue
code is removed. Table pagination calls only /accounts, with the existing page
cache. Search uses private/account-directory.sqlite3, a snapshot containing only
API account number, customer code, name and normalized search text; it never uses
Excel records or fetches customer details while typing. Matching supports all name
parts at word starts, case/accents/spacing, account prefixes, exact-account ranking
and pagination. Clear restores the live account table.

The bank API has no documented name-search parameter. Prepare its private search
index once when enabling this mode. In Administrator PowerShell on HMB-APPSVR:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-ApiMode.ps1
```

The script downloads account-identifier pages only, builds the index atomically,
selects API mode and restarts the existing task. It requires the approved API key
already saved privately; if FinTrak rejects it or rate-limits the refresh, the script
stops before changing data source. Resolve the key with IT rather than publishing
it. At the observed size, the one-time index refresh needs 53 requests of 100 rows.
Do not rerun this refresh on every browser load. For normal later code updates,
pull and restart the task without rebuilding the index. Refresh it manually with
`.\.venv\Scripts\python.exe -m backend.account_directory` when account names or
identifiers change. A failed refresh preserves the previous complete snapshot.
Names/accounts added since the snapshot will not appear in search until refreshed.
The table itself still uses current API pages.

The API reported 5,260 raw rows. Three identical joined duplicate rows were
collapsed in the search index. Five account numbers had conflicting customer
identity/name rows; they are stored in a private review table and excluded from
search, leaving 5,246 unambiguous searchable accounts. In live table pages those
known conflicts display a warning and disable View details. Same-page conflicts
are also detected without the index. Identical duplicate rows within an API page
are shown once, so upstream totals can exceed visible unique account counts.
The detail request includes the selected customer code and returns HTTP 409 if
that code no longer matches. Comment loading begins only after identity validation.

View details uses identity-matched accountLookup, customer, summary and CASA
responses, then optional Excel contact supplements. The cached returned balance
controls only the detail dialog: negative is red; zero/positive is green. A missing,
invalid or placeholder balance stays neutral, including when opening the next
record after a coloured one. Decimal sign handling preserves zero and rejects NaN,
Infinity, currency-labelled and malformed number strings. This is a per-account
balance-sign display following the user's rule, not a new verified all-loan status
or an aggregate judgement across a customer's other accounts. No status column
or debt-status text is restored.

Verification: 54 tests discovered, 52 passed and two optional checks skipped.
Tests cover table loading without background threads/details, private API-only
name/account search, pagination, failed refresh preservation, duplicate/conflict
handling, selected-code checks, and negative/zero/positive/missing balance tones.
JavaScript and PowerShell syntax passed. Live refresh completed with the counts
above. The API table returned 25 rows while detail lookup was deliberately blocked
by a test assertion. Browser checks passed for API list, name search, account-number
search, Clear, hidden status and a green zero-balance detail dialog. Negative and
unknown tones were tested with fictional values, not by scanning customer balances.
Local preview is in API mode. Company-server activation still requires the commands
above with its valid API key; the new setup was not run remotely.

## Debit-first table with Credit/All filters (latest)

The account-list API now supplies accountBalance. The private directory refresh
reads that field and stores only its sign classification (debit, credit, unknown),
not the numeric amount. The new balance_side column is used for global counts,
pagination and search, rather than filtering only the current 25-row API page.
Default HTTP requests select Debit; negative balances classify as Debit and zero
or positive balances classify as Credit per the user's chosen rule. Missing or
invalid values are Unverified and appear only in All; they are never assumed Credit.
The table has a Debit / Credit column with red/green labels and no balance amount.
View details retains the numeric balance and its sign-based background.

Name and account-number search work inside the selected filter. Clear clears the
query but keeps the filter; changing the filter starts at page 1. The index now
serves blank-query table pages too, so opening/paging/searching the directory makes
no customer/CASA/summary calls. View details remains the only detail fetch action.
This is a snapshot of the selected account's balance sign, not a verified aggregate
loan classification across the customer's other accounts. The update timestamp
is shown explicitly. It does not update automatically as bank balances change.

After pulling the new version, refresh the existing identifier directory once and
restart via the existing API-mode script (valid server API key required):

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-ApiMode.ps1
```

An older directory without balance_side shows an explicit refresh instruction
instead of silently treating unknown accounts as Credit or claiming no debit
accounts exist. Refresh again when up-to-date positions are needed. It currently
requires 53 list-page requests per refresh; avoid repeated refreshes during an API
cooldown. A future API-side Debit/Credit filter would enable more efficient live
filtered pagination. Existing identity-conflict exclusions and duplicate handling
are preserved. Current refresh: 498 Debit and 4,748 Credit/zero accounts among
5,246 unambiguous accounts; five conflicting account identities remain for IT review.

Verification: 56 tests discovered, 54 passed and two optional checks skipped.
Tests cover default Debit, Credit including zero, All including unknown positions,
combined name/account filters, totals/pagination, no numeric balance in table JSON,
neutral missing values and invalid filter handling. JavaScript syntax passed.
Browser checks confirmed all 25 default rows labelled Debit, Credit/All counts,
and a real Debit detail dialog with a red background. No detail requests run in
bulk. Company-server activation still requires the refresh command above.

## UI refinement and highest-debt ordering (latest)

The Homebase logo, red palette, DM Sans and responsive header/sidebar remain.
Search/results cards now share border, radius, spacing and shadow treatments.
The compact account filter sits alongside the results heading/count rather than
stretching above the table. Table headers, separators, row spacing, account-number
alignment, action buttons, badges and pagination are consistent. Detail dialogs
have clearer spacing and a constrained height; red/green balance backgrounds remain.
Comments load the same DM Sans font. Keyboard outlines remain on interactive
controls; the main anchor target no longer draws a large outline across the page.

Debit accounts are now ranked from greatest amount owed to smallest (most negative
balance first), including across result pages and name-search results. All shows
debits first using the same rank, followed by Credit and unknown records. Credit
records retain name ordering. Exact account-number matches remain first for an
account-number query. The selected filter is unchanged by Clear. A small Highest
debt first indicator makes the ordering visible without displaying amounts.

The API transport parses JSON decimal values as Decimal. During directory refresh,
negative amounts are compared as exact decimals and assigned a stable integer rank;
only that rank is saved, not the numeric balances. Leading-zero account IDs and
stable tie ordering are preserved. New directory schema requires a one-time refresh:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-ApiMode.ps1
```

Older directories show a refresh instruction rather than a misleading unsorted
highest-debt claim. The existing valid API key is required. As before, directory
positions and ranks describe the displayed snapshot time; refresh when current
positions/order are needed. Details still fetch the selected account on click.

Verification: 57 tests discovered, 55 passed and two optional checks skipped.
The added sort test verifies large close decimal amounts, stable cross-page order,
search ordering and rank-only storage. JavaScript syntax passed. Live directory
refresh succeeded. HTTP verification confirmed correct ordering across 50 rows
on two Debit pages and no numeric balance fields in the table response. Browser
visual review confirmed the updated cards, compact filter, typography/table layout
and Highest debt first indicator at the available compact viewport. Server rollout
remains the pull/refresh command above; no company-server process was changed here.

## Balance column and sort controls (latest)

The table now displays the accountBalance already returned by /api/fintrak/accounts.
No CASA/customer request is added to populate table amounts. Directory refresh now
retains an exact decimal balance string in the private SQLite snapshot, plus the
existing sign classification and sort ranks. Table JSON returns balance and a
formatted balanceDisplay (thousands separators, two decimal places). Zero is shown
as 0.00; unavailable amounts show Not supplied. The exact supplied decimal string
is available in the cell tooltip. No currency symbol is invented because the list
response does not identify currency. Detailed account/currency information remains
available through View details. All customer data and the balance snapshot remain
private and ignored by Git.

Sort choices are Highest debt first (default), Name A-Z, Name Z-A, Balance low to
high, Balance high to low, Account number ascending and Account number descending.
The sort is an allowlisted server-side parameter, applied before pagination and
combined with the active name/account query and Debit/Credit/All filter. Unknown
balances sort last in either balance direction. Exact Decimal ranks avoid float
precision errors; balance sorting uses the signed balance, so negative amounts
come before zero/positive amounts in ascending order. Highest debt first preserves
the requested most-negative-first Debit ordering. Sort and filter changes start at
page 1; Clear clears the text query while keeping the selected controls.

The compact sort selector shares styling/alignment with the account filter. The
Balance column is right-aligned with tabular digits and Debit/Credit colours.
Wider financial tables scroll within their card on compact screens so names,
account numbers and amounts remain readable. Homebase branding and click-only
contact retrieval are preserved. The visible timestamp applies to the stored
balances too; they are not an automatic real-time feed.

Refresh the existing server snapshot once after pulling this schema update:

```powershell
Set-Location C:\Apps\HomebaseRecoverySearch
git pull --ff-only origin main
.\deploy\Enable-ApiMode.ps1
```

Verification: 58 tests discovered, 56 passed and two optional checks skipped.
Tests cover all six selectable ascending/descending sorts across pages, default
highest debt, signed balances, zero formatting, missing values, query/filter
composition and rejecting invalid sort strings. JavaScript syntax passed. A live
account-list refresh supplied the amounts. Browser checks confirmed the Balance
column, formatted amounts, alphabetical order and descending balance order;
default highest-debt sorting was restored afterward. Onsite rollout and snapshot
refresh still need the command above with the server's valid API key.

## Debit low/high direction correction (latest)

Within the Debit filter, low to high now sorts the magnitude of debt: -10, -100,
-1000. High to low sorts -1000, -100, -10. Those two options are labelled Debt:
low to high / Debt: high to low while Debit is selected. Credit and All retain
normal signed-balance ordering and the Balance wording. Highest debt first remains
the default. This uses the existing ranks; no account-directory refresh is needed.

Verification: 59 tests discovered, 57 passed and two optional checks skipped.
A new regression test checks both debt directions. JavaScript syntax passed.
Live HTTP requests confirmed monotonic amount-owed ordering in both directions.
Deploy with git pull, stop/start the HomebaseRecoverySearch scheduled task, then
refresh the browser. No API requests or data-file migration are required by the fix.

## Debtor-only Highest debt option and related corrections (latest)

Highest debt first is available only when Show is Debit. Credit and All hide and
disable that option. If it was selected when leaving Debit, both the UI and backend
normalize it to Name A-Z, including direct requests carrying the old combination.
Returning to Debit makes the option available again while retaining any other
valid sort the user chose. Initial page load still defaults to Debit/highest debt.
Debit amount low/high retains its corrected amount-owed interpretation; Credit
and All balance sorts retain signed numeric ordering.

Related corrections from the filter/sort review:
- Control changes cancel a pending typing debounce and use the visible search text.
- Obsolete failed requests cannot overwrite newer results or modal/comment content.
- Account identity-mismatch refresh guidance is shown, and comment navigation is
  exposed only after the selected account/customer identity check succeeds.
- An absent, unreadable or invalid account directory shows the refresh instruction
  with the current controls; it never silently substitutes unfiltered API rows or
  starts account lookups while searching.
- Finite numeric Decimal/scientific representations retain their correct sign;
  booleans, nonfinite and invalid values remain unknown. Detail colour checks use
  the original numeric value rather than an intermediate display string.
- A duplicate API account with conflicting balances now cancels directory refresh
  and preserves the previous complete snapshot rather than arbitrarily taking
  the first balance. Conflicting customer identities retain their review handling.

Verification: 65 Python tests discovered, 63 passed and two optional checks skipped;
three frontend interaction tests passed with `node --test frontend/app.test.cjs`.
JavaScript syntax checks passed. New coverage includes non-Debit sort normalization,
missing/corrupt directories, conflicting balances, numeric representation edge
cases, rapid typing plus control changes, obsolete network errors and safe identity
mismatch messages. Browser checks passed for Debit/Credit/All option visibility,
effective sort selection, retained typed query across a filter change and returning
to the default highest-debt view. These checks used the existing private directory;
no bank API calls or customer/comment database edits were needed.

Deploy by pulling main and restarting the existing HomebaseRecoverySearch scheduled
task, then refresh the browser. No schema change or directory refresh is required
for these fixes. The bank-response validation corrections apply on subsequent
ordinary detail requests and the next explicit directory refresh. Onsite rollout
still needs to be performed on HMB-APPSVR.

## Sideways-scroll instruction (latest)

The user clarified that only the horizontal scrollbar under the wide table should
be hidden, not Previous/Next pagination. Native horizontal scrolling remains
available. A short Scroll sideways to view all columns instruction appears only
when the visible table overflows its container; a ResizeObserver keeps it in sync
with layout changes. An overflowing table is keyboard-focusable and references
the hint for assistive technology; Left/Right arrows scroll it. Page/vertical
scrollbars and pagination remain unchanged. Loading hides the old hint.

Verification: four frontend interaction tests passed, including overflow/no-overflow
and hidden-table states. JavaScript syntax passed. Browser checks confirmed the
hint on the compact layout and successful keyboard horizontal scrolling. Earlier
backend verification remains 65 tests discovered, 63 passed and two optional checks
skipped. No customer data was changed. This hint change is static; when deploying
it together with the preceding debtor-only backend fixes, pull main and restart
the existing scheduled task once, then refresh the browser. No directory download
or migration is required.

# Homebase Recovery Search

## Current version

Homebase-branded recovery search using the live FinTrak API at
http://10.10.5.51:4001. The current screen accepts full account numbers only.
It starts empty; spreadsheet records and name search are disabled. Earlier
sections below describe historical implementation stages. See API-only search
at the end for the current setup and verification.

## Current data import

- Imported 4,344 named records from customer info.xlsx. Per the latest user
  instruction, six records without names are excluded from borrowers and retained
  only in private import_review; two completely blank rows are skipped.
  Supplied person and company names are preserved. No Name not supplied rows
  appear in the borrower list. The workbook has 4,352 rows below the header.
- Two rows contain an unlabelled ninth column. Their complete original values
  are retained in private import_unmapped for review, not guessed into a field.
- Some AccountName values look like addresses. Source values are preserved;
  cleaning those records requires confirmation from the data owner.
- Phone text and leading zeros are preserved. Empty cells and NULL markers become
  unavailable values, displayed as Not supplied. Original workbook is unchanged.
- There are no account numbers, balances or verified debt statuses in this file.
  In debt remains the user-requested display label. No status/prototype notes or
  version labels appear in the screen header or below the search bar.
- The old five-contact frontend dataset has been replaced and removed.
- Customer records are stored in private/recovery.sqlite3, outside the frontend
  and excluded from source control. No credentials or original workbook copies
  are stored in source. Private review tables are not exposed through the API.

## Search behavior

- Results update automatically 250 ms after typing pauses. Search/Enter runs
  immediately; Clear cancels pending typing searches and restores the full list.
- Name parts can be entered in any order. All supplied parts must match.
- Matching ignores case, accents, punctuation and repeated spaces.
- Partial parts match word starts, avoiding unrelated middle-of-word matches.
- Exact account matches rank first, then exact normalized names, then whole-name
  prefixes, then other name-token matches. Ties use name and a stable record ID.
- Account matching is ready for text account numbers, preserving zeros and
  ignoring spaces/hyphens. Actual account search awaits source account numbers;
  it is covered using fictional accounts in tests.
- Duplicate names remain separate records, never merged by name.
- Blank search and Clear restore all records, 25 per page. Previous/Next controls
  provide server-side pagination. Search cancels stale requests so old results
  cannot replace a newer search. Loading, no-match and connection-failure states
  are implemented. Queries are bounded and use parameterized SQL.
- Matching is deterministic; there is no automatic typo correction. The current
  token query scans the local dataset; large-scale MSSQL indexing is future work.
- Details load individually and contain only phone numbers, email addresses,
  residential address, employer and employer address. Missing values are explicit.

## Stack and setup

Python 3.12 standard-library HTTP server, SQLite, openpyxl for importing, and
plain HTML/CSS/JavaScript. The backend serves the frontend and API from one origin.
No Node build or frontend package installation is needed.

From this project folder, for a fresh environment:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements.txt
.\.venv\Scripts\python -m backend.import_customers 'C:\Users\HP\Downloads\customer info.xlsx'
.\.venv\Scripts\python -m backend.server
```

In the current environment openpyxl was already installed, so the commands
actually run were:

```powershell
python -m backend.import_customers 'C:\Users\HP\Downloads\customer info.xlsx'
python -m backend.server
```

Open http://127.0.0.1:8012 . Stop with Ctrl+C in the server terminal.
The old static server on port 8011 was stopped. Opening the HTML directly or
using python -m http.server is no longer sufficient: search requires the backend.
The importer validates headers before replacing the local dataset, and uses a
transaction. Rerunning replaces the current local import rather than appending.
Spreadsheet IDs are based on source row numbers; reordered spreadsheets are not
suitable as a stable identifier source for future saved notes or cases.

## Backend structure and future sources

- backend/import_customers.py: validates/imports approved workbook contact columns.
- backend/repository.py: normalization, search ranking and BorrowerRepository
  search/get contract; SQLite implementation and optional read-only MSSQL adapter.
- backend/server.py: local HTTP/API entry point and frontend static allowlist.
- backend/mssql_schema.sql: canonical SQL Server schema for an approved separate
  database, or a reference for a read-only view from the data provider.
- docs/INTEGRATION.md: exact JSON contract, field mapping, MSSQL setup and API
  handoff instructions. Replacing the repository keeps browser code unchanged.
- requirements-mssql.txt: optional pyodbc dependency; not installed for local use.
- .env.example: process environment configuration examples, without secrets.

The MSSQL adapter exists, but no live SQL Server connection, schema creation or
migration was performed. The future external API adapter awaits its approved
URL, authentication, search/pagination semantics and response schema. Switching
sources will require mapping/testing that contract; it is not a zero-work switch.
Prefer the approved Loans API if provided rather than direct access to its database.

## Local access and branding

The server binds only to 127.0.0.1:8012, rejects cross-site browser requests,
disables caching and omits customer search terms from server logs. Only explicit
frontend files can be served; private databases and the old data script return
404. No authentication exists yet: this is a local development app, not a deployed
bank service. Do not expose it to the network before adding authenticated access.

Homebase logo/assets, DM Sans, red #e6171d and the established responsive layout
remain. CSS uses one property per line, blank lines and labelled sections as the
user requested. DM Sans loads from Google Fonts with a system-font fallback.

## Verification — 11 December 2026

Backend/search checks:

```powershell
python -m unittest backend.test_search -v
# With imported data and the server running, include live integration checks:
$env:RUN_LIVE_API_TESTS = '1'
python -m unittest backend.test_search -v
python -m compileall -q backend
```

All 10 tests passed with live checks enabled. They cover exact-match ranking,
reordered names, accents/punctuation, word boundaries, duplicate names, fictional
account exact/prefix matching, injection/wildcards, stable pagination, details,
invalid API requests, missing records, no-store headers and blocked private paths.
All eight imported contact columns across the original 4,344 named rows were reconciled
against the source workbook. Local mean search latency was approximately 4–6 ms
across 20 runs; this excludes browser/network time and is not an MSSQL benchmark.

UI checks through the actual localhost backend passed: original total 4,344, reversed
name search, contact dialog including a supplied leading-zero phone, no-match,
Clear, Next to page 2 and Previous back to page 1. Visual review of the compact
contact dialog passed. Additional desktop/mobile widths and live MSSQL execution
have not been checked. Loading/error states exist; backend unavailability was not
simulated in the browser.

## Next unfinished step

Review the imported source anomalies with the data owner, then obtain the Loans
team's API specification or approved MSSQL view. Add authentication, officer access
rules and the operational status source before shared deployment. Production
hosting, audit policy and large-dataset indexing remain future work.

## Information flags — 11 December 2026

The Information column has been removed at the user's request. The detail
warning remains, and the backend checks presence of name, at least one phone, at least one email,
residential address, employer and employer address. Secondary phone/email fields
are alternatives, not separately required. Account numbers are excluded from the
check until the source supplies them. Complete info means presence only, not
verification that contacts work or addresses are correct. These are initial
completeness rules, not bank policy or a finding about a borrower's conduct.

Details show an amber warning naming the missing categories. The debt status
remains In debt, separately from information completeness. List and detail APIs
include isIncomplete and missingFields, calculated centrally by the repository.
Company names are retained; records are never classified or removed by a guess
about whether their name belongs to a company.

All 11 tests passed with live API checks enabled, including a new check for
alternative phones/emails and missing-field categories. A database check confirmed
zero blank names in borrowers. Browser refresh showed 4,344 records, no unnamed
rows, visible completeness badges, and the detail warning for missing contacts.
Search-as-you-type remains enabled with its 250 ms pause and request cancellation.

## Borrower comments — 11 December 2026

View details now shows a No comments yet or numbered comments link. This opens
a dedicated page at /borrowers/{id}/comments, not a nested popup. Add comments
and review newest-first history there. There is only one recovery officer, so
no officer-name input is needed. Each saved comment has a server-generated UTC
timestamp, displayed in Lagos time with its date and year. The page links back
to that borrower's details. Older comments load in batches of 25.

Comments are append-only, limited to 4,000 characters and stored in the private
activity.sqlite3 database, separate from replaceable customer imports. Save
retries use request IDs to avoid duplicates. No edit/delete controls are provided.
Back up both private databases to retain customer data and activity history.
Comments do not write to the Loans app or its future API. Authentication remains
unfinished; the local single-officer label is not a verified user identity.

Customer IDs currently come from spreadsheet row positions. Comment identity
also checks the normalized name/account to avoid attaching history to a changed
name at the same row. This does not resolve duplicate-name identity, row reorders
or name changes: reconcile IDs before reimporting a changed workbook or switching
to the live API. History remains stored but may not appear after a source identity
change. Stable bank-issued borrower IDs are required before long-term live use.

Verification: unit tests cover persisted storage, separate borrower histories,
changed-name isolation, retry deduplication, conflicting retries and older-history
pagination. Browser checks on a temporary fictional borrower verified the separate
page, comment saving without a name field, persistence after refresh, displayed
date/time and the updated count on returning to details. The test borrower and
its comments were removed afterward.

Run the combined checks with the server running and imported workbook available:

```powershell
$env:RUN_LIVE_API_TESTS = '1'
python -m unittest backend.test_activity backend.test_search -v
```

## Navigation refinements — 11 December 2026

Opening a borrower reveals a single contextual Comments link in the sidebar. The Comments page marks that sidebar item active. Its former plain Back to borrower link is now a styled View borrower action aligned with the heading. The borrower details dialog closes on a click outside its bounds, while clicks inside keep it open. Browser verification passed for inside/outside clicks, sidebar navigation, the comments layout and the View borrower return action.


Sidebar simplification: removed the Selected borrower label and name. Only one Comments navigation item appears for the current borrower.

## FinTrak API connection — 17 December 2026

The user supplied the shared backend at http://10.10.5.133:4000/api-docs/.
The FinTrak read API uses the x-api-key header. Its documented read endpoints are:

- GET /api/fintrak/customers/{cCode}: customer-view rows by CCode.
- GET /api/fintrak/casa?customerCode=...: account-view rows by CustCode.

backend/fintrak.py implements these read-only calls with encoded customer codes,
a 10-second timeout, response-size limits, JSON validation, sanitized errors and
redirect rejection so the key cannot be forwarded to a different host. It does
not expose raw customer-view fields to the frontend. The key and base URL are in
private/fintrak.json, excluded by the existing private/ ignore rule; they can be
overridden by RECOVERY_API_BASE_URL and RECOVERY_API_KEY environment variables.
Do not commit or serve that private file. The API key is never returned to the UI.

Actual verification performed: documentation fetched from the supplied internal
server; the supplied key was accepted by a read-only CASA lookup using a deliberately
nonexistent connection-check code, returning success with zero rows. No customer
enumeration, source changes or financial operations were performed. The network
check required sandbox-approved local-network access. Run python -m backend.fintrak
from an office-network environment to repeat that check without printing the key.

The app has NOT switched away from SQLite search. The published FinTrak operations
require a customer code and do not document name search, account-number search or
customer listing/pagination for this key. The customer response schema permits
arbitrary columns rather than naming them. Needed next: one authorized customer
code to verify the actual field names and stable identity, plus the API team's
approved name/account search endpoint (or another authorized source/index mapping
names and account numbers to CCode). Do not guess CCode from an account number,
brute-force customer codes, label an empty response as a real search result, or
silently mix spreadsheet identities with API identities/comments.

Checks: python -m unittest backend.test_fintrak backend.test_activity backend.test_search -q
passed (15 discovered, 13 executed, 2 live-local-server checks skipped). New tests
cover API-key headers, code encoding, read-only requests, timeout, invalid codes/
responses and sanitized failures. Full end-to-end API search and UI verification
await the missing search contract and sample customer code.

Latest API lookup verification: both documented FinTrak endpoints accepted the supplied test customer code but returned zero customer rows and zero CASA/account rows. No field mapping or live lookup screen was enabled from an empty response. Next step is to obtain a CCode confirmed present in integration.vw_Banking_Customers and/or a CustCode present in integration.vw_Banking_Casa, or have the API team verify why the supplied code is absent from those views. The API key remained backend-only and no raw customer values were logged.


## Corrected FinTrak address

The user corrected the authoritative documentation URL to
http://10.10.5.51:4001/api-docs/. Private backend configuration now uses
http://10.10.5.51:4001; environment overrides still take precedence. The supplied
key was accepted by this host. Its FinTrak Read API documents the customer-code
and CASA endpoints plus GET /api/fintrak/accountLookup?accountNumber=..., matching
ProductAcctNo and joining CustCode = CCode. FintrakClient.account_lookup now supports
this read-only endpoint with text identifiers and preserved leading zeros.

The user-supplied identifier was tried exactly through customer-code, CASA and
account-number lookups; all returned success with zero rows. No field mapping is
inferred from empty records. This new service still does not document name search
or a paginated customer list. The app therefore continues to use its current
spreadsheet-backed search until a populated authorized sample can verify actual
contact columns and customer identity. Needed next: a full account number known
to exist in this service's ProductAcctNo column, or a verified CCode.

## Live account search — current behavior

Account-number search is now connected end to end to the approved FinTrak API.
Numeric queries (optionally containing spaces/hyphens) use the exact account lookup;
leading zeros are preserved and never added or removed. Alphabetic name searches
and the blank initial listing continue using the existing local repository. The
API does not provide name search, account prefix search or a live customer list.
No-match API responses stay empty; network/authentication failures return an error
rather than silently falling back to a spreadsheet match. Search-as-you-type and
the Search button use the same backend behavior.

Implementation: backend/live_accounts.py wraps the local repository with exact
account lookup. It calls GET /api/fintrak/accountLookup?accountNumber=... and checks
that returned ProductAcctNo exactly matches the requested text. Customer details
are enriched from GET /api/fintrak/customers/{CCode}. Ambiguous account/customer
responses are rejected instead of selecting an arbitrary customer. Only approved
fields are returned to the browser:

- AccountName → name; ProductAcctNo → account; CCode/CustCode → customerCode.
- CHPhone/CMphone → home/mobile phone; CPEmail/Email2 → primary/other email.
- CCOResidence → residence; CNOEmployer/CEmployAddress → employer/office address.

The API returns additional identity, biometric and internal fields; those are not
forwarded to the browser. Raw API payloads and keys are not written into source,
frontend files or logs. A bounded 30-second in-memory cache reduces repeated calls
when opening details and comments. An API debt status is unavailable: live rows
therefore show Not provided, rather than inheriting the old In debt display label.
Local imported rows keep their existing display behavior.

Live detail routes use an ft- account prefix. Comments for API records use a
FinTrak-specific identity based on the stable customer code, preserving history
across accounts and name changes for that customer. Spreadsheet comments are not
automatically merged by name; any future migration needs an explicit mapping.

Run from this folder with the saved private configuration:

```powershell
python -m backend.server
```

Open http://127.0.0.1:8012 and enter a full account number, including all leading
zeros. API access requires the office network. Environment variables override
private/fintrak.json as documented above. RECOVERY_LIVE_ACCOUNTS defaults to 1;
set it to 0 only to run the local repository without live account lookup. Keep
RECOVERY_SOURCE=sqlite for the current imported name search, or use the optional
MSSQL repository once separately configured. The application still binds locally
and does not implement shared production authentication.

Verification: the user-authorized test account returned one live result through
our backend. Detail responses contained the expected account/customer identifiers,
phone numbers, email, residence and employer fields while excluding unrelated
identity/internal fields. Browser checks passed for typing the account, opening
its populated detail dialog, opening its Comments page, returning to details,
rejecting the shorter zero-truncated number and continuing to search local names.
No comments were added to the real customer's record during testing.

The combined automated suite includes account-string preservation, routing,
contact enrichment, field filtering, API failure handling, mismatched/ambiguous
results, caching and stable live comment identity. Run:

```powershell
$env:RUN_LIVE_API_TESTS = '1'
python -m unittest backend.test_live_accounts backend.test_fintrak backend.test_activity backend.test_search -q
```

Next unfinished step: obtain an approved live name-search endpoint if required,
then add authentication, authorization and deployment controls before shared use.
Do not infer loan balances or debt status from CASA savings-account fields.

## API-only search — current configuration

Per the user's latest instruction, the default RECOVERY_SOURCE is now api.
The initial screen is empty and prompts for a complete account number. Numeric
queries go directly to FinTrak through our backend; name queries do not search
spreadsheet records. Clear restores the empty screen. Labels and input now say
Account number and retain leading zeros. Results and details are live API data.
The spreadsheet database is retained privately for possible future use, but is
not queried or exposed by the default repository. Old spreadsheet detail URLs
and their comment endpoints return not found in API mode; saved data is retained.
Live customer comments continue to work with their stable FinTrak customer code.

Run python -m backend.server and open http://127.0.0.1:8012 . Existing processes
must restart to load the new backend. RECOVERY_SOURCE=api is also shown in
.env.example; process environment overrides take precedence. An explicitly
selected legacy sqlite/mssql mode remains available in code for development,
but is not the active default. No import is needed for live account search.

Verification: all 22 combined checks passed with live-local-server checks enabled.
New tests confirm that API-only mode returns no local records for blank/name
queries, rejects old local detail IDs, and still routes account numbers correctly.
Browser verification confirmed zero imported rows on startup, a successful live
account search, opening populated customer details and Clear returning to an
empty account-search screen. Existing source databases and comment history were
not deleted. Future work: authenticated shared deployment and live name search
only when an approved API endpoint becomes available.

# Future API and MSSQL integration

The browser calls our local backend, never SQL Server directly. The current
SQLite repository can be replaced behind BorrowerRepository.search/get in
backend/repository.py. Keep this JSON contract and the browser stays unchanged.

## Search

GET /api/borrowers?q=Ada%20Okafor&page=1&pageSize=25

```json
{
  "items": [{"id": "stable-source-id", "name": "Fictional Example", "account": "0000123", "status": "In debt"}],
  "total": 1,
  "page": 1,
  "pageSize": 25
}
```

Default page size 25; maximum 100. Queries are limited to 100 characters and
8 whitespace-separated parts. All supplied name tokens must match word starts,
in any order; accents, case and punctuation are normalized. Exact account then
exact normalized name then full-name prefix then other token matches determine
ranking. Ties use normalized name and stable record ID. Account search strips
spaces/hyphens, preserves leading zeros and uses prefix matching. Duplicate names
remain separate records. No automatic typo correction or middle-of-word search.

The SQLite implementation uses parameterized SQL over normalized search fields.
Word matching currently scans the modest local dataset; indexes do not eliminate
that scan. Before using millions of MSSQL records, implement an indexed token
lookup or appropriate SQL Server full-text query and benchmark the same contract.

## Details

GET /api/borrowers/{id}

```json
{
  "id": "stable-source-id", "name": "Fictional Example", "account": "0000123",
  "status": "In debt", "homePhone": "", "mobilePhone": "",
  "email": "", "otherEmail": "", "address": "", "employer": "", "office": ""
}
```

Empty or null contact values mean unavailable. Do not fabricate missing contacts.
Do not return BVN, NIN, documents or unrelated source fields. List responses omit
contact details; details load individually. IDs must be stable source keys, never
names. Spreadsheet row-based IDs are provisional and change if source rows move.

## Connecting the API being built by the other team

Once supplied, implement ApiBorrowerRepository with search/get, map their payload
into the above fields, and select it in get_repository. Ask for the approved URL,
server-side authentication method, response schema, stable IDs, pagination, rate
limits and borrower visibility rules. Store credentials only on the backend.
Use HTTPS, timeouts, explicit errors and the same matching/ranking semantics.
If the upstream API cannot search precisely, agree an authorized local sync/index
rather than downloading all customer records on every search. No external API
adapter or live API connection is claimed to exist yet.

## MSSQL adapter

SqlRepository already supports read-only MSSQL queries through optional pyodbc.
It is not tested against a live SQL Server yet. Supply dbo.borrowers as a table
or view matching backend/mssql_schema.sql. Use the default dbo schema for the
read-only application's database user. Do not run the schema in the Loans database.
Prefer the approved Loans API if that is what its team provides; its internal
use of MSSQL does not require our app to have direct database access.

Prepare a dedicated environment when SQL Server access is agreed:

```powershell
python -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-mssql.txt
$env:RECOVERY_SOURCE = 'mssql'
# Set RECOVERY_MSSQL_CONNECTION_STRING privately before starting the server.
.\.venv\Scripts\python -m backend.server
```

Install Microsoft ODBC Driver 18 for SQL Server on the host. Use an approved
connection string with encryption and certificate validation. Connection strings
are read from environment variables, never committed or sent to the browser.
The app executes SELECT statements only. Grant SELECT only on the approved view.

For migration into a separate recovery database, an authorized administrator can
create the supplied schema and copy the canonical borrower columns from SQLite,
using parameterized inserts and preserving IDs and account strings. For each row,
search_name is one leading space plus normalize(name), and account_key is
account_key(account), using functions in repository.py. Keep these updated on
source changes. Validate row counts, duplicates, contact fields and search behavior
before switching RECOVERY_SOURCE. No migration into a live database was performed.

Microsoft reference for parameterized SQL Server queries:
https://learn.microsoft.com/en-us/sql/connect/python/mssql-python/executing-queries?view=sql-server-ver17

## Errors and access

400: invalid input. 404: unknown borrower or route. 503: unavailable data source.
The local server suppresses customer query logs, sends no-store headers and serves
only an explicit static-file allowlist. It rejects cross-site browser API requests.
It binds only to 127.0.0.1:8012. Authentication, role authorization, TLS hosting,
audit policy and an operational debt-status source are unfinished production work.

## Completeness metadata

List and detail objects additionally include isIncomplete (boolean) and
missingFields (array of display labels). The central completeness function in
repository.py checks name, one phone, one email, residence, employer and employer
address; it checks presence, not authenticity. Preserve named companies and people.
The importer excludes blank names from borrower results and retains those source
rows only for private review. Apply the same exclusion in future API adapters.

## Borrower comments

GET /api/borrowers/{id}/comments returns items, total and nextBefore. Items
contain id, author (fixed local Recovery officer), text and createdAt (UTC ISO).
Use ?before={nextBefore} for older entries, 25 per batch. POST the same URL with
JSON {"text":"Follow-up note", "requestId":"UUID"}. The server supplies date/time
and the fixed single-officer label. Returns 201 with the saved comment. Retrying
the same UUID and text returns the existing record; changing its content fails.
No edit/delete endpoints exist. Validate max 4,000 characters and reject blank text.

The separate activity store is private/activity.sqlite3; it is not a table in the
source Loans database. Future shared deployment needs stable bank borrower IDs
and an approved activity store (which may be a separate MSSQL database). Migrate
activity alongside customer identity mapping; changing RECOVERY_SOURCE alone
does not migrate historical comments. Reconcile spreadsheet row IDs before
reimporting reordered/changed files.

## Supplied FinTrak API: confirmed transport and missing search

On 17 December 2026, the supplied key was accepted by the documented read-only
CASA endpoint. backend/fintrak.py now provides configured_client().customer(cCode)
and configured_client().accounts(cCode). Secret configuration stays in the ignored
private/fintrak.json or backend environment variables. See README for verification.

The supplied documentation only publishes customer-code lookups for this key:
http://10.10.5.133:4000/api-docs/#/

A search adapter is not enabled: name/account search and stable-ID/field mapping
are not documented. Obtain those before selecting an API repository. Do not use
unrelated Internet Banking, identity-vault or Direct Debit endpoints with this
key; those have separate authentication and are outside the recovery search task.

## Corrected service and account lookup

The authoritative host is now http://10.10.5.51:4001, with documentation at
/api-docs/. GET /api/fintrak/accountLookup?accountNumber=... matches ProductAcctNo
and joins CASA/customer views using CustCode = CCode. Use
configured_client().account_lookup(account_number); keep the identifier as text.
The same x-api-key header applies. Customer/CASA lookup methods remain available.
A supplied test identifier returned no rows in all three documented operations;
no unverified column mapping or live search repository is enabled.

## Enabled live-account adapter

AccountLookupRepository now wraps the configured SQLite/MSSQL repository. Numeric
queries use FinTrak exact account lookup; names use the local repository. Details
with ft- account IDs are live and enrich allowlisted fields from the CCode
customer lookup. See README for the exact column mapping and verification.

Responses add source=fintrak and customerCode. Live status is Not provided because
the approved endpoints do not establish debt. Comments use a FinTrak customer-code
namespace and are not merged with row-derived spreadsheet identities. CCode must
remain stable and unique within the approved bank source. No shared/API comment
write operation is performed; comments remain in the private local activity store.

Current default is RECOVERY_SOURCE=api: AccountLookupRepository has no local fallback. Blank or name queries return an empty prompt, local IDs return no record, and numeric account lookups remain live. Private imported data is retained but inactive.

## Office hosting

backend/wsgi.py adapts the existing routes for Waitress. backend/office_server.py
requires private/office-hosting.json and always binds loopback. IIS provides HTTPS,
Windows Authentication and the approved group authorization. A generated proxy
secret is overwritten by IIS on forwarded requests and checked by the backend;
Host and POST Origin are restricted to the configured site. Never send that secret
to the browser or check in generated deploy/iis-site/web.config.

The prepared Windows installer registers a Local Service startup task, configures
a separate IIS site/app pool and a subnet-restricted HTTPS firewall allowance.
Use deploy/README.md. It has not been run on the company server from this chat.

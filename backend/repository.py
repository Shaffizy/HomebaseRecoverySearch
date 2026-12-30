"""Database-independent borrower contract and parameterized data adapters."""
import os
import re
import sqlite3
import unicodedata
from contextlib import closing
from pathlib import Path
from typing import Protocol

ROOT = Path(__file__).resolve().parents[1]
DB_PATH = ROOT / 'private' / 'recovery.sqlite3'
FIELDS = ('id', 'name', 'account', 'home_phone', 'mobile_phone', 'email', 'other_email', 'address', 'employer', 'office')
JSON_FIELDS = ('id', 'name', 'account', 'homePhone', 'mobilePhone', 'email', 'otherEmail', 'address', 'employer', 'office')


def normalize(value):
    value = unicodedata.normalize('NFKD', value).casefold()
    value = ''.join(c for c in value if not unicodedata.combining(c))
    return ' '.join(re.sub(r'[^\w]+', ' ', value, flags=re.UNICODE).replace('_', ' ').split())


def account_key(value):
    return re.sub(r'[\s-]', '', value).casefold()


def like_literal(value):
    return value.replace('!', '!!').replace('%', '!%').replace('_', '!_').replace('[', '![')


def completeness(record):
    def present(key):
        value = record.get(key)
        return bool(value and str(value).strip() and str(value).strip().upper() != 'NULL')

    missing = []
    for label, keys in [
        ('Borrower name', ('name',)),
        ('Phone number', ('homePhone', 'mobilePhone')),
        ('Email address', ('email', 'otherEmail')),
        ('Residential address', ('address',)),
        ('Employer', ('employer',)),
        ('Employer address', ('office',)),
    ]:
        if not any(present(key) for key in keys):
            missing.append(label)
    return {'isIncomplete': bool(missing), 'missingFields': missing}


class BorrowerRepository(Protocol):
    def search(self, query: str, page: int, page_size: int, position: str = 'all', sort: str = 'highest-debt') -> dict: ...
    def get(self, record_id: str) -> dict | None: ...


class SqlRepository:
    """SQLite for local imports; SQL Server reads the same canonical columns."""
    def __init__(self, path=DB_PATH, connection_string=None):
        self.path = Path(path)
        self.connection_string = connection_string

    def connect(self):
        if self.connection_string:
            import pyodbc  # Optional: install only when connecting MSSQL.
            return pyodbc.connect(self.connection_string, timeout=5)
        return sqlite3.connect(self.path.as_uri() + '?mode=ro', uri=True, timeout=5)

    def search(self, query, page, page_size, position='all',sort='highest-debt'):
        name = normalize(query)
        tokens = list(dict.fromkeys(name.split()))
        account = account_key(query)
        if query.strip() and not tokens:
            return {'items': [], 'total': 0, 'page': page, 'pageSize': page_size}
        params = []
        where = ''
        if tokens:
            # All supplied name parts must match word starts; order is irrelevant.
            clauses = []
            for token in tokens:
                clauses.append("search_name LIKE ? ESCAPE '!'")
                params.append('% ' + like_literal(token) + '%')
            where = ' WHERE ((' + ' AND '.join(clauses) + ') OR (account_key <> \'\' AND account_key LIKE ? ESCAPE \'!\'))'
            params.append(like_literal(account) + '%')
        rank = 'CASE WHEN account_key <> \'\' AND account_key = ? THEN 0 WHEN search_name = ? THEN 1 WHEN search_name LIKE ? ESCAPE \'!\' THEN 2 ELSE 3 END'
        rank_params = [account, ' ' + name, ' ' + like_literal(name) + '%']
        paging = ' OFFSET ? ROWS FETCH NEXT ? ROWS ONLY' if self.connection_string else ' LIMIT ? OFFSET ?'
        page_params = [(page - 1) * page_size, page_size] if self.connection_string else [page_size, (page - 1) * page_size]
        with closing(self.connect()) as connection:
            cursor = connection.cursor()
            exclusion = self.exclusion_filter(connection)
            if exclusion:
                where += (' AND ' if where else ' WHERE ') + exclusion
            total = cursor.execute('SELECT COUNT(*) FROM borrowers' + where, params).fetchone()[0]
            rows = cursor.execute('SELECT ' + ', '.join(FIELDS) + ' FROM borrowers' + where + ' ORDER BY ' + rank + ', search_name, id' + paging, params + rank_params + page_params).fetchall()
        items = []
        for row in rows:
            contact = dict(zip(JSON_FIELDS, row))
            items.append({key: contact[key] for key in ('id', 'name', 'account')} | {'status': 'Not verified'} | completeness(contact))
        return {'items': items, 'total': total, 'page': page, 'pageSize': page_size,
                'source':'mssql' if self.connection_string else 'spreadsheet'}

    def get(self, record_id):
        with closing(self.connect()) as connection:
            exclusion = self.exclusion_filter(connection)
            row = connection.cursor().execute('SELECT ' + ', '.join(FIELDS) + ' FROM borrowers WHERE id = ?' + (' AND '+exclusion if exclusion else ''), [record_id]).fetchone()
        if not row:
            return None
        contact = dict(zip(JSON_FIELDS, row))
        return contact | {'status': 'Not verified'} | completeness(contact)

    def exclusion_filter(self, connection):
        if self.connection_string:
            return ''
        if not connection.execute("SELECT 1 FROM sqlite_master WHERE type='table' AND name='borrower_exclusions'").fetchone():
            return ''
        # Match the saved name too: a later import reusing a row ID for another
        # person must not silently inherit an old exclusion.
        return 'NOT EXISTS (SELECT 1 FROM borrower_exclusions e WHERE e.borrower_id=borrowers.id AND e.borrower_name=borrowers.name)'


def get_repository():
    from .data_source import selected_source
    source = selected_source()
    if source == 'api':
        from .live_accounts import AccountLookupRepository
        return AccountLookupRepository()
    if source == 'sqlite':
        repository = SqlRepository()
    elif source == 'mssql':
        connection = os.environ.get('RECOVERY_MSSQL_CONNECTION_STRING')
        if not connection:
            raise RuntimeError('MSSQL connection configuration is missing.')
        repository = SqlRepository(connection_string=connection)
    else:
        raise RuntimeError('Unsupported RECOVERY_SOURCE.')
    if source != 'sqlite' and os.environ.get('RECOVERY_LIVE_ACCOUNTS', '0') == '1':
        from .live_accounts import AccountLookupRepository
        return AccountLookupRepository(repository)
    return repository

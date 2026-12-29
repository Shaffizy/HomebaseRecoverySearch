"""Import only approved contact fields, atomically replacing the local dataset."""
import argparse
from contextlib import closing
import json
import sqlite3
from pathlib import Path
from uuid import NAMESPACE_URL, uuid5

import openpyxl
from .repository import DB_PATH, account_key, normalize

EXPECTED = ['AccountName', 'CUSTOME HOUSE NUMBER', 'CUSTOMER MOBILE NUMBER', 'CUSTOMER EMAIL ADDRESS', 'CUSTOMER EMAIL ADDRESS', 'RESIDENCE', 'EMPLOYER', 'EMPLOYER ADDRESS']


def text(value):
    if value is None:
        return ''
    value = str(value).strip()
    return '' if value.upper() == 'NULL' else value


def import_workbook(source, destination=DB_PATH):
    workbook = openpyxl.load_workbook(source, read_only=True, data_only=True)
    try:
        sheet = workbook.worksheets[0]
        rows = sheet.iter_rows(values_only=True)
        headers = [text(v) for v in next(rows)][:8]
        if headers != EXPECTED:
            raise ValueError('Unexpected contact column layout; import cancelled.')
        imported = []
        excluded = []
        extra = 0
        blank = 0
        unmapped = []
        for row_number, row in enumerate(rows, 2):
            if not any(text(v) for v in row):
                blank += 1
                continue
            values = [text(v) for v in row[:8]]
            extra += int(any(text(v) for v in row[8:]))
            if any(text(v) for v in row[8:]):
                unmapped.append((row_number, json.dumps([text(v) for v in row])))
            if not values[0]:
                excluded.append((row_number, json.dumps(values)))
                continue
            # Import IDs are stable for the same workbook row. No name deduplication.
            record_id = str(uuid5(NAMESPACE_URL, f'homebase-recovery:customer-info:row:{row_number}'))
            name, home, mobile, email, other_email, address, employer, office = values
            imported.append((record_id, name, '', home, mobile, email, other_email, address, employer, office, ' ' + normalize(name), account_key('')))
        destination = Path(destination)
        destination.parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(destination)) as connection, connection:
            connection.execute('CREATE TABLE IF NOT EXISTS borrowers (id TEXT PRIMARY KEY, name TEXT NOT NULL, account TEXT NOT NULL, home_phone TEXT, mobile_phone TEXT, email TEXT, other_email TEXT, address TEXT, employer TEXT, office TEXT, search_name TEXT NOT NULL, account_key TEXT NOT NULL)')
            connection.execute('CREATE TABLE IF NOT EXISTS import_review (source_row INTEGER, contact_values TEXT)')
            connection.execute('CREATE INDEX IF NOT EXISTS ix_borrowers_name ON borrowers(search_name, id)')
            connection.execute('CREATE INDEX IF NOT EXISTS ix_borrowers_account ON borrowers(account_key)')
            connection.execute('CREATE TABLE IF NOT EXISTS import_unmapped (source_row INTEGER, source_values TEXT)')
            connection.execute('DELETE FROM import_unmapped')
            connection.executemany('INSERT INTO import_unmapped VALUES (?, ?)', unmapped)
            connection.execute('DELETE FROM borrowers')
            connection.execute('DELETE FROM import_review')
            connection.executemany('INSERT INTO borrowers VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)', imported)
            connection.executemany('INSERT INTO import_review VALUES (?, ?)', excluded)
        return {'imported': len(imported), 'unnamed_for_review': len(excluded), 'blank_rows_skipped': blank, 'rows_with_unmapped_extra_columns': extra}
    finally:
        workbook.close()


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('workbook', type=Path)
    args = parser.parse_args()
    print(json.dumps(import_workbook(args.workbook)))

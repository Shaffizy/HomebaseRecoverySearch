"""Private contact supplements from the previously supplied workbook.

Never modify the API or infer debt/financial values. A full-name match is labelled
as such; duplicate names/customers are excluded rather than guessed.
"""
import argparse
from collections import defaultdict
from contextlib import closing
import json
from pathlib import Path
import sqlite3
import tempfile

from .fintrak import configured_client, FintrakError
from .repository import ROOT, JSON_FIELDS, FIELDS

PATH = ROOT / 'private' / 'contact-supplements.json'
CONTACT_FIELDS = ('homePhone','mobilePhone','email','otherEmail','address','employer','office')


def name_key(value):
    # Do not reorder words, remove punctuation or use fuzzy/partial matching.
    return ' '.join(str(value or '').split()).casefold()


def supplied(value):
    return value is not None and str(value).strip().casefold() not in ('','null','not supplied','not provided','n/a')


def build(rows, client):
    local = defaultdict(list)
    for row in rows:
        if supplied(row.get('name')):
            local[name_key(row['name'])].append(row)
    live = defaultdict(set)
    page, total, seen = 1, None, 0
    while True:
        result = client.list_accounts(page, 100)
        if total is None:
            total = result['totalCount']
        if result['totalCount'] != total:
            raise FintrakError('Account list changed during matching; retry the supplement import.')
        for item in result['data']:
            name, code = name_key(item.get('customerName')), str(item.get('customerCode') or '').strip()
            if name and code:
                live[name].add(code)
        seen += len(result['data'])
        if seen >= total:
            break
        if not result['data'] or page >= 10000:
            raise FintrakError('Account list ended before its reported total; import cancelled.')
        page += 1
    candidates = defaultdict(list)
    report = {'sourceRows':sum(map(len,local.values())), 'matchedCustomers':0,
              'ambiguousNames':0,'unmatchedNames':0}
    for name, group in local.items():
        codes = live.get(name, set())
        if not codes:
            report['unmatchedNames'] += 1
            continue
        if len(group) != 1 or len(codes) != 1:
            report['ambiguousNames'] += 1
            continue
        contact = {key:str(group[0][key]).strip() for key in CONTACT_FIELDS if supplied(group[0].get(key))}
        if contact:
            candidates[next(iter(codes))].append({'nameKey':name,'fields':contact})
    matches = {code:entries[0] for code,entries in candidates.items() if len(entries) == 1}
    report['matchedCustomers'] = len(matches)
    return {'version':1,'matchMethod':'unique exact full name','customers':matches}, report


def apply(record, path=PATH):
    if not path.exists():
        return record
    # Private supplement corruption must be visible, not silently ignored.
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    if data.get('version') != 1 or not isinstance(data.get('customers'),dict):
        raise ValueError('Invalid private contact supplement file.')
    match = data['customers'].get(record.get('customerCode'))
    if not match or match.get('nameKey') != name_key(record.get('name')):
        return record
    result = dict(record)
    filled = []
    for key in CONTACT_FIELDS:
        value = match.get('fields',{}).get(key)
        if not supplied(result.get(key)) and isinstance(value,str) and supplied(value):
            result[key] = value
            filled.append(key)
    if filled:
        result['supplementFields'] = filled
        result['supplementNote'] = 'Some contact details come from the Excel import, matched by full name. Verify before use.'
    return result


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    source = parser.add_mutually_exclusive_group(required=True)
    source.add_argument('--database',type=Path)
    source.add_argument('--workbook',type=Path)
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        database = args.database
        if args.workbook:
            from .import_customers import import_workbook
            database = Path(tmp)/'contacts.sqlite3'
            import_workbook(args.workbook,database)
        with closing(sqlite3.connect(database.resolve().as_uri()+'?mode=ro',uri=True)) as conn:
            rows = [dict(zip(JSON_FIELDS,row)) for row in conn.execute('SELECT '+','.join(FIELDS)+' FROM borrowers')]
        payload, report = build(rows,configured_client())
    PATH.parent.mkdir(parents=True,exist_ok=True)
    pending = PATH.with_suffix('.tmp')
    pending.write_text(json.dumps(payload,ensure_ascii=False),encoding='utf-8')
    pending.replace(PATH)
    print(json.dumps(report))


if __name__ == '__main__':
    main()

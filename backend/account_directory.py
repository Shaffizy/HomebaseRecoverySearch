"""Private searchable snapshot of API account identifiers, not customer details."""
import json
import sqlite3
from contextlib import closing
from pathlib import Path
from .fintrak import configured_client, FintrakError
from .repository import ROOT, normalize, account_key, like_literal

PATH = ROOT / 'private' / 'account-directory.sqlite3'


def refresh(client, path=PATH):
    import re
    path.parent.mkdir(parents=True,exist_ok=True)
    pending=path.with_name(path.stem+'.pending.sqlite3')
    if pending.exists():
        raise ValueError('An account-directory refresh is already pending. Check the previous import before retrying.')
    try:
        with closing(sqlite3.connect(pending)) as db, db:
            db.execute('CREATE TABLE accounts (account TEXT PRIMARY KEY, name TEXT NOT NULL, customer_code TEXT NOT NULL, search_name TEXT NOT NULL)')
            db.execute('CREATE TABLE ambiguous_accounts (account TEXT PRIMARY KEY)')
            db.execute('CREATE INDEX ix_account_name ON accounts(search_name,account)')
            page,total,seen,stored,duplicates=1,None,0,0,0
            while True:
                payload=client.list_accounts(page,100)
                if total is None: total=payload['totalCount']
                if total != payload['totalCount']:
                    raise FintrakError('The account list changed during refresh; retry later.')
                for row in payload['data']:
                    name=str(row.get('customerName') or '').strip()
                    code=str(row.get('customerCode') or '').strip()
                    account=row.get('accountNumber')
                    if not name or name.casefold() in ('null','not supplied'): continue
                    if not isinstance(account,str) or not re.fullmatch(r'[0-9]{1,50}',account) or not code or len(code)>50:
                        raise FintrakError('Invalid account identifier in the API directory.')
                    if db.execute('SELECT 1 FROM ambiguous_accounts WHERE account=?',(account,)).fetchone():
                        continue
                    try:
                        db.execute('INSERT INTO accounts VALUES (?,?,?,?)',(account,name,code,' '+normalize(name)))
                    except sqlite3.IntegrityError:
                        previous=db.execute('SELECT name,customer_code FROM accounts WHERE account=?',(account,)).fetchone()
                        if previous != (name,code):
                            db.execute('DELETE FROM accounts WHERE account=?',(account,))
                            db.execute('INSERT INTO ambiguous_accounts VALUES (?)',(account,))
                            stored-=1
                            continue
                        duplicates+=1
                        continue
                    stored+=1
                seen+=len(payload['data'])
                if seen>=total: break
                if not payload['data'] or page>=10000:
                    raise FintrakError('Incomplete account directory; existing search data was preserved.')
                page+=1
            ambiguous=db.execute('SELECT COUNT(*) FROM ambiguous_accounts').fetchone()[0]
        pending.replace(path)
        return {'accounts':stored,'apiPages':page,'identicalDuplicateRows':duplicates,'ambiguousAccountsExcludedFromSearch':ambiguous}
    finally:
        if pending.exists(): pending.unlink()


def search(query,page,page_size,path=PATH):
    if not path.exists(): return None
    tokens=list(dict.fromkeys(normalize(query).split()))
    number=account_key(query)
    if not tokens:
        return {'items':[],'total':0,'page':page,'pageSize':page_size,'source':'fintrak'}
    clauses=['search_name LIKE ? ESCAPE \'!\'' for _ in tokens]
    params=['% '+like_literal(token)+'%' for token in tokens]
    where=' WHERE (('+' AND '.join(clauses)+") OR account LIKE ? ESCAPE '!')"
    params.append(like_literal(number)+'%')
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        total=db.execute('SELECT COUNT(*) FROM accounts'+where,params).fetchone()[0]
        rows=db.execute('SELECT account,name,customer_code FROM accounts'+where+
                        " ORDER BY CASE WHEN account=? THEN 0 WHEN search_name=? THEN 1 ELSE 2 END,search_name,account LIMIT ? OFFSET ?",
                        params+[number,' '+normalize(query),page_size,(page-1)*page_size]).fetchall()
    items=[{'id':'ft-'+account,'account':account,'name':name,'customerCode':code,'source':'fintrak'} for account,name,code in rows]
    return {'items':items,'total':total,'page':page,'pageSize':page_size,'source':'fintrak','searchByName':True}


def ambiguous_accounts(path=PATH):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return {row[0] for row in db.execute('SELECT account FROM ambiguous_accounts')}


if __name__ == '__main__':
    try:
        print(json.dumps(refresh(configured_client())))
    except (FintrakError,ValueError) as error:
        print(str(error))
        raise SystemExit(1)

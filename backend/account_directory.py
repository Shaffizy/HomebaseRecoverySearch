"""Private searchable snapshot of API account identifiers, not customer details."""
import json
import sqlite3
from decimal import Decimal
from datetime import datetime, timezone
from contextlib import closing
from pathlib import Path
from .fintrak import configured_client, FintrakError
from .balances import balance_tone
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
            db.execute('CREATE TABLE accounts (account TEXT PRIMARY KEY, name TEXT NOT NULL, customer_code TEXT NOT NULL, search_name TEXT NOT NULL, balance_side TEXT NOT NULL, debt_rank INTEGER NOT NULL DEFAULT 0)')
            db.execute('CREATE TABLE ambiguous_accounts (account TEXT PRIMARY KEY)')
            db.execute('CREATE TABLE metadata (refreshed_at TEXT NOT NULL)')
            db.execute('CREATE INDEX ix_account_name ON accounts(search_name,account)')
            page,total,seen,stored,duplicates=1,None,0,0,0
            debit_amounts={}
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
                        tone=balance_tone(row.get('accountBalance'))
                        side={'negative':'debit','nonnegative':'credit'}.get(tone,'unknown')
                        db.execute('INSERT INTO accounts (account,name,customer_code,search_name,balance_side) VALUES (?,?,?,?,?)',(account,name,code,' '+normalize(name),side))
                        if side == 'debit': debit_amounts[account]=Decimal(str(row['accountBalance']).replace(',',''))
                    except sqlite3.IntegrityError:
                        previous=db.execute('SELECT name,customer_code FROM accounts WHERE account=?',(account,)).fetchone()
                        if previous != (name,code):
                            db.execute('DELETE FROM accounts WHERE account=?',(account,))
                            debit_amounts.pop(account,None)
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
            # Exact decimal ranking: retain only the order, never the balance
            # amount, in the private searchable account snapshot.
            ranked=sorted(debit_amounts,key=lambda account:(debit_amounts[account],account))
            db.executemany('UPDATE accounts SET debt_rank=? WHERE account=?',[(rank,account) for rank,account in enumerate(ranked,1)])
            db.execute('CREATE INDEX ix_debit_rank ON accounts(balance_side,debt_rank,account)')
            ambiguous=db.execute('SELECT COUNT(*) FROM ambiguous_accounts').fetchone()[0]
            db.execute('INSERT INTO metadata VALUES (?)',(datetime.now(timezone.utc).isoformat(),))
            sides=dict(db.execute('SELECT balance_side,COUNT(*) FROM accounts GROUP BY balance_side').fetchall())
        pending.replace(path)
        return {'accounts':stored,'apiPages':page,'identicalDuplicateRows':duplicates,'ambiguousAccountsExcludedFromSearch':ambiguous,'positions':sides}
    finally:
        if pending.exists(): pending.unlink()


def search(query,page,page_size,path=PATH,position='all'):
    if position not in ('debit','credit','all'):
        raise ValueError('Choose Debit, Credit or All.')
    if not path.exists(): return None
    tokens=list(dict.fromkeys(normalize(query).split()))
    number=account_key(query)
    params=[]
    conditions=[]
    if query.strip() and not tokens:
        conditions.append('0=1')
    elif tokens:
        clauses=["search_name LIKE ? ESCAPE '!'" for _ in tokens]
        conditions.append('(('+' AND '.join(clauses)+") OR account LIKE ? ESCAPE '!')")
        params.extend(['% '+like_literal(token)+'%' for token in tokens])
        params.append(like_literal(number)+'%')
    if position != 'all':
        conditions.append('balance_side=?')
        params.append(position)
    where=' WHERE '+' AND '.join(conditions) if conditions else ''
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        columns={row[1] for row in db.execute('PRAGMA table_info(accounts)')}
        if not {'balance_side','debt_rank'}.issubset(columns):
            return {'items':[],'total':0,'page':page,'pageSize':page_size,'source':'fintrak',
                    'searchByName':True,'positionFilter':True,'position':position,
                    'prompt':'Refresh the account directory',
                    'message':'Run Enable-ApiMode.ps1 on the server to load the new API balance information.'}
        refreshed_at=db.execute('SELECT refreshed_at FROM metadata').fetchone()[0]
        total=db.execute('SELECT COUNT(*) FROM accounts'+where,params).fetchone()[0]
        rows=db.execute('SELECT account,name,customer_code,balance_side FROM accounts'+where+
                        " ORDER BY CASE WHEN account=? THEN 0 ELSE 1 END, CASE balance_side WHEN 'debit' THEN 0 WHEN 'credit' THEN 1 ELSE 2 END, debt_rank,search_name,account LIMIT ? OFFSET ?",
                        params+[number,page_size,(page-1)*page_size]).fetchall()
    items=[{'id':'ft-'+account,'account':account,'name':name,'customerCode':code,
            'source':'fintrak','accountPosition':{'debit':'Debit','credit':'Credit'}.get(side,'Unverified')} for account,name,code,side in rows]
    return {'items':items,'total':total,'page':page,'pageSize':page_size,'source':'fintrak',
            'searchByName':True,'positionFilter':True,'position':position,'asOf':refreshed_at,'sort':'highest-debt',
            'mode':'listing' if not query.strip() else 'search'}


def ambiguous_accounts(path=PATH):
    with closing(sqlite3.connect(path.resolve().as_uri()+'?mode=ro',uri=True)) as db:
        return {row[0] for row in db.execute('SELECT account FROM ambiguous_accounts')}


if __name__ == '__main__':
    try:
        print(json.dumps(refresh(configured_client())))
    except (FintrakError,ValueError) as error:
        print(str(error))
        raise SystemExit(1)

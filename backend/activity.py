"""Append-only local activity store, separate from replaceable customer imports."""
import hashlib
import sqlite3
from contextlib import closing
from datetime import datetime, timezone
from .repository import ROOT, normalize

PATH = ROOT / 'private' / 'activity.sqlite3'


def identity(record):
    if record.get('source') == 'fintrak' and record.get('customerCode'):
        return hashlib.sha256(('fintrak-customer:' + record['customerCode']).encode()).hexdigest()
    return hashlib.sha256((record['id'] + '\n' + normalize(record['name']) + '\n' + (record.get('account') or '')).encode()).hexdigest()


def connect(path=PATH):
    path.parent.mkdir(parents=True, exist_ok=True)
    db = sqlite3.connect(path, timeout=10)
    db.execute('CREATE TABLE IF NOT EXISTS comments (id INTEGER PRIMARY KEY AUTOINCREMENT, request_id TEXT NOT NULL UNIQUE, borrower_key TEXT NOT NULL, author TEXT NOT NULL, body TEXT NOT NULL, created_at TEXT NOT NULL)')
    db.execute('CREATE INDEX IF NOT EXISTS ix_comments_borrower ON comments(borrower_key, id)')
    db.commit()
    return db


def listing(record, before=None, path=PATH):
    with closing(connect(path)) as db:
        total = db.execute('SELECT COUNT(*) FROM comments WHERE borrower_key=?', (identity(record),)).fetchone()[0]
        params = [identity(record)]
        where = 'borrower_key = ?'
        if before is not None:
            where += ' AND id < ?'
            params.append(before)
        rows = db.execute('SELECT id, author, body, created_at FROM comments WHERE '+where+' ORDER BY id DESC LIMIT 26', params).fetchall()
    items = [dict(zip(('id', 'author', 'text', 'createdAt'), row)) for row in rows[:25]]
    return {'items': items, 'total': total, 'nextBefore': items[-1]['id'] if len(rows)>25 else None}


def add(record, author, text, request_id, path=PATH):
    key = identity(record)
    stamp = datetime.now(timezone.utc).isoformat()
    with closing(connect(path)) as db, db:
        db.execute('INSERT OR IGNORE INTO comments (request_id,borrower_key,author,body,created_at) VALUES (?,?,?,?,?)', (request_id,key,author,text,stamp))
        row = db.execute('SELECT id,borrower_key,author,body,created_at FROM comments WHERE request_id=?', (request_id,)).fetchone()
        if row[1:4] != (key, author, text):
            raise ValueError('Comment request conflicts with a previous save.')
    return dict(zip(('id','author','text','createdAt'), (row[0],row[2],row[3],row[4])))

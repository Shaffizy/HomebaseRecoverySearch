"""Privately select API or the existing Excel import without altering comments."""
import argparse
import json
import os
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / 'private' / 'data-source.json'


def selected_source(path=CONFIG):
    source = json.loads(path.read_text(encoding='utf-8-sig')).get('source') if path.exists() else os.environ.get('RECOVERY_SOURCE','api')
    if source not in ('api','sqlite','mssql'):
        raise ValueError('Invalid data source configuration.')
    return source


def select(source, path=CONFIG, database=None):
    if source not in ('api','sqlite'):
        raise ValueError('Choose api or sqlite.')
    count = None
    if source == 'sqlite':
        from .repository import SqlRepository, DB_PATH
        count = SqlRepository(database or DB_PATH).search('',1,1)['total']
        if count < 1:
            raise ValueError('The Excel import has no named borrower records.')
    path.parent.mkdir(parents=True,exist_ok=True)
    pending = path.with_suffix('.tmp')
    pending.write_text(json.dumps({'source':source}),encoding='utf-8')
    pending.replace(path)
    return {'source':source,'borrowers':count}


if __name__ == '__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('source',choices=('api','sqlite'))
    args=parser.parse_args()
    print(json.dumps(select(args.source)))

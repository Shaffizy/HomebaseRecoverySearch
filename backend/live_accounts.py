"""Live exact account lookups alongside the existing local name search."""
import re
import threading
import time
from .fintrak import configured_client, FintrakError
from .repository import completeness


def clean(value):
    if value is None:
        return ''
    value = str(value).strip()
    return '' if value.upper() == 'NULL' else value


class LiveAccountService:
    def __init__(self, client_factory=configured_client):
        self.client_factory = client_factory
        self.cache = {}
        self.lock = threading.RLock()

    def lookup(self, account, enrich=False):
        if not re.fullmatch(r'[0-9]{1,50}', account):
            raise ValueError('Account number must contain 1 to 50 digits.')
        key = (account, enrich)
        with self.lock:
            now = time.monotonic()
            cached = self.cache.get(key)
            if cached and cached[0] > now:
                return dict(cached[1]) if cached[1] else None
            client = self.client_factory()
            rows = client.account_lookup(account)
            # Never accept a partial/mismatched account returned by an upstream service.
            matches = [row for row in rows if isinstance(row.get('ProductAcctNo'), str) and row['ProductAcctNo'].strip() == account and clean(row.get('AccountName'))]
            if rows and not matches:
                raise FintrakError('API returned an unexpected account record.')
            if len(matches) > 1:
                raise FintrakError('API returned multiple matching account records; review is required.')
            record = None
            if matches:
                row = matches[0]
                code = clean(row.get('CCode') or row.get('CustCode'))
                if not code or len(code) > 50:
                    raise FintrakError('Customer code is missing from the account response.')
                customer = {}
                if enrich:
                    customers = client.customer(code)
                    exact = [r for r in customers if clean(r.get('CCode')) == code]
                    if len(exact) > 1 or (customers and not exact):
                        raise FintrakError('API customer identity could not be matched safely.')
                    if exact:
                        customer = exact[0]
                def contact(field):
                    return clean(customer.get(field)) or clean(row.get(field))
                record = {
                    'id': 'ft-' + account, 'source': 'fintrak', 'customerCode': code,
                    'name': clean(row['AccountName']), 'account': account,
                    'homePhone': contact('CHPhone'), 'mobilePhone': contact('CMphone'),
                    'email': contact('CPEmail'), 'otherEmail': contact('Email2'),
                    'address': contact('CCOResidence'), 'employer': contact('CNOEmployer'),
                    'office': contact('CEmployAddress'), 'status': 'Not provided',
                }
                record.update(completeness(record))
            if len(self.cache) >= 128:
                self.cache.clear()
            self.cache[key] = (time.monotonic() + 30, record)
            return dict(record) if record else None


SERVICE = LiveAccountService()


class AccountLookupRepository:
    def __init__(self, local=None, service=SERVICE):
        self.local = local
        self.service = service

    def search(self, query, page, page_size):
        account = re.sub(r'[\s-]', '', query)
        if account and re.fullmatch(r'[0-9]+', account):
            if len(account) > 50:
                raise ValueError('Account number is too long.')
            record = self.service.lookup(account)
            items = []
            if record and page == 1:
                items.append({k: record[k] for k in ('id','name','account','status','source','customerCode')})
            return {'items':items,'total':int(record is not None),'page':page,'pageSize':page_size,'source':'fintrak'}
        if self.local is not None:
            return self.local.search(query,page,page_size)
        return {'items': [], 'total': 0, 'page': page, 'pageSize': page_size,
                'source': 'fintrak', 'prompt': 'Search by account number',
                'message': 'Enter the complete account number, including leading zeros.'}

    def get(self, record_id):
        if record_id.startswith('ft-'):
            account = record_id[3:]
            if not re.fullmatch(r'[0-9]{1,50}', account):
                return None
            return self.service.lookup(account, enrich=True)
        return self.local.get(record_id) if self.local is not None else None

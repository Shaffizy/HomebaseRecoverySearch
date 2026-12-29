"""Paginated live account listing and exact account lookups."""
import re
import threading
import time
from .fintrak import configured_client, FintrakError
from .repository import completeness


def clean(value):
    if value is None:
        return ''
    value = str(value).strip()
    return '' if value.casefold() in ('null','not supplied','not provided','n/a') else value


def merge_api_fields(customer, account, casa):
    """Only combine equivalent, approved fields from identity-matched responses."""
    fields = {
        'homePhone':('CHPhone',), 'mobilePhone':('CMphone',),
        'email':('CPEmail','Email'), 'otherEmail':('Email2',),
        'address':('CCOResidence',), 'employer':('CNOEmployer',),
        'office':('CEmployAddress',), 'workPhone':('CofPhone',),
        'contactAddress':('CCOContact',),
        'correspondenceAddress':('CorrespondenceAddr',),
        'registeredOffice':('RegisteredOffice',),
    }
    merged = {}
    sources = {}
    for key, aliases in fields.items():
        merged[key] = ''
        for label, row in (('Customer API',customer),('Account lookup API',account),('CASA API',casa)):
            value = next((clean(row.get(alias)) for alias in aliases if clean(row.get(alias))), '')
            if value:
                merged[key], sources[key] = value, label
                break
    for key, field in (('productName','ProductName'),('balance','Balance'),('currency','Currency')):
        merged[key] = clean(casa.get(field)) or clean(account.get(field))
        if merged[key]: sources[key] = 'CASA API' if clean(casa.get(field)) else 'Account lookup API'
    merged['apiFieldSources'] = sources
    return merged


class LiveAccountService:
    def __init__(self, client_factory=configured_client):
        self.client_factory = client_factory
        self.cache = {}
        self.lock = threading.RLock()

    def listing(self, page, page_size):
        payload = self.client_factory().list_accounts(page, page_size)
        items = []
        seen = set()
        for row in payload['data']:
            name = clean(row.get('customerName'))
            account = row.get('accountNumber')
            code = clean(row.get('customerCode'))
            if not name:
                continue
            if not isinstance(account, str) or not re.fullmatch(r'[0-9]{1,50}', account) or not code or len(code) > 50 or account in seen:
                raise FintrakError('FinTrak returned an invalid or duplicate account identifier.')
            seen.add(account)
            items.append({'id':'ft-'+account,'source':'fintrak','name':name,
                          'account':account,'customerCode':code,'status':'Not provided'})
        return {'items':items,'total':payload['totalCount'],'page':page,
                'pageSize':page_size,'source':'fintrak','mode':'listing'}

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
                casa = {}
                if enrich:
                    accounts = client.accounts(code)
                    exact_accounts = [r for r in accounts if isinstance(r.get('ProductAcctNo'), str) and r['ProductAcctNo'].strip() == account]
                    if len(exact_accounts) > 1 or any(clean(r.get('CustCode')) != code for r in exact_accounts):
                        raise FintrakError('API account identity could not be matched safely.')
                    if exact_accounts:
                        casa = exact_accounts[0]
                    customers = client.customer(code)
                    exact = [r for r in customers if clean(r.get('CCode')) == code]
                    if len(exact) > 1 or (customers and not exact):
                        raise FintrakError('API customer identity could not be matched safely.')
                    if exact:
                        customer = exact[0]
                record = {
                    'id': 'ft-' + account, 'source': 'fintrak', 'customerCode': code,
                    'name': clean(row['AccountName']), 'account': account,
                    'status': 'Not provided',
                    **merge_api_fields(customer,row,casa),
                }
                if enrich:
                    from .supplements import apply
                    record = apply(record)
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
        if not query.strip() and self.local is None:
            return self.service.listing(page, page_size)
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

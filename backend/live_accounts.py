"""Paginated live account listing and exact account lookups."""
import re
import threading
import time
import queue
from .fintrak import configured_client, FintrakError, FintrakRateLimit
from .repository import completeness


def clean(value):
    if value is None:
        return ''
    value = str(value).strip()
    return '' if value.casefold() in ('null','not supplied','not provided','n/a') else value


def merge_api_fields(customer, account, casa, summary=None):
    """Only combine equivalent, approved fields from identity-matched responses."""
    fields = {
        'homePhone':('CHPhone',), 'mobilePhone':('CMphone','CMPhone'),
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
        for label, row in (('Customer API',customer),('Customer summary API',summary or {}),('Account lookup API',account),('CASA API',casa)):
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
    def __init__(self, client_factory=configured_client, prefetch=True):
        self.client_factory = client_factory
        self.cache = {}
        self.lock = threading.RLock()
        # Serialize repeated lookups of the same account without blocking all
        # other accounts during upstream network requests. Fixed-size locks.
        self.account_locks = [threading.RLock() for _ in range(32)]
        self.customer_locks = [threading.RLock() for _ in range(32)]
        self.customer_cache = {}
        self.page_cache = {}
        self.prefetch = prefetch
        self.pending = set()
        self.queue = queue.Queue(maxsize=128)
        self.worker = None

    def queue_details(self, account):
        if not self.prefetch:
            return
        with self.lock:
            if account in self.pending or self.queue.full():
                return
            self.pending.add(account)
            self.queue.put_nowait(account)
            if self.worker is None:
                self.worker = threading.Thread(target=self.prefetch_loop,daemon=True,name='account-details')
                self.worker.start()

    def prefetch_loop(self):
        while True:
            account = self.queue.get()
            try:
                self.lookup(account,enrich=True)
            except FintrakRateLimit as error:
                # This wait is in a daemon worker, never in a browser request.
                threading.Event().wait(error.retry_after)
            except (FintrakError,ValueError):
                pass
            finally:
                with self.lock:
                    self.pending.discard(account)
                self.queue.task_done()
            # At most four upstream calls per account, spaced to reserve API
            # capacity for interactive searches and page navigation.
            threading.Event().wait(16)

    def customer_rows(self, client, method, code):
        key = (method,code)
        with self.customer_locks[hash(code) % len(self.customer_locks)]:
            with self.lock:
                cached = self.customer_cache.get(key)
            if cached and cached[0] > time.monotonic():
                return cached[1]
            rows = getattr(client,method)(code)
            allowed = {'CCode','CustCode','ProductAcctNo','CHPhone','CMphone','CMPhone',
                       'CPEmail','Email','Email2','CCOResidence','CNOEmployer',
                       'CEmployAddress','CofPhone','CCOContact','CorrespondenceAddr',
                       'RegisteredOffice','ProductName','Balance','Currency'}
            rows = [{key:value for key,value in row.items() if key in allowed} for row in rows]
            with self.lock:
                if len(self.customer_cache) >= 512:
                    self.customer_cache.clear()
                self.customer_cache[key] = (time.monotonic()+120,rows)
            return rows

    def listing(self, page, page_size):
        key = (page,page_size)
        with self.lock:
            saved = self.page_cache.get(key)
        stale = False
        if saved and saved[0] > time.monotonic():
            payload = saved[1]
        else:
            try:
                payload = self.client_factory().list_accounts(page,page_size)
                with self.lock:
                    if len(self.page_cache) >= 16: self.page_cache.clear()
                    self.page_cache[key] = (time.monotonic()+120,payload)
            except FintrakError:
                if not saved or saved[0]+780 < time.monotonic():
                    raise
                payload, stale = saved[1], True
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
        for item in items:
            with self.lock:
                cached = self.cache.get((item['account'],True))
            detail = cached[1] if cached and cached[0] > time.monotonic() else None
            if detail and detail['customerCode'] == item['customerCode']:
                item.update({key:detail[key] for key in ('isIncomplete','missingFields')})
                item['detailsChecked'] = True
            else:
                item['detailsChecked'] = False
                self.queue_details(item['account'])
        return {'items':items,'total':payload['totalCount'],'page':page,
                'pageSize':page_size,'source':'fintrak','mode':'listing',
                'message':'Showing a previously loaded account page while the bank API is unavailable.' if stale else ''}

    def lookup(self, account, enrich=False):
        if not re.fullmatch(r'[0-9]{1,50}', account):
            raise ValueError('Account number must contain 1 to 50 digits.')
        key = (account, enrich)
        with self.account_locks[hash(account) % len(self.account_locks)]:
            now = time.monotonic()
            with self.lock:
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
                summary = {}
                if enrich:
                    accounts = self.customer_rows(client,'accounts',code)
                    exact_accounts = [r for r in accounts if isinstance(r.get('ProductAcctNo'), str) and r['ProductAcctNo'].strip() == account]
                    if len(exact_accounts) > 1 or any(clean(r.get('CustCode')) != code for r in exact_accounts):
                        raise FintrakError('API account identity could not be matched safely.')
                    if exact_accounts:
                        casa = exact_accounts[0]
                    customers = self.customer_rows(client,'customer',code)
                    exact = [r for r in customers if clean(r.get('CCode')) == code]
                    if len(exact) > 1 or (customers and not exact):
                        raise FintrakError('API customer identity could not be matched safely.')
                    if exact:
                        customer = exact[0]
                    summaries = self.customer_rows(client,'customer_summary',code)
                    exact_summary = [r for r in summaries if clean(r.get('CCode')) == code]
                    if len(exact_summary) > 1 or (summaries and not exact_summary):
                        raise FintrakError('API customer summary identity could not be matched safely.')
                    if exact_summary:
                        summary = exact_summary[0]
                record = {
                    'id': 'ft-' + account, 'source': 'fintrak', 'customerCode': code,
                    'name': clean(row['AccountName']), 'account': account,
                    'status': 'Not provided',
                    **merge_api_fields(customer,row,casa,summary),
                }
                if enrich:
                    from .supplements import apply
                    record = apply(record)
                record.update(completeness(record))
            with self.lock:
                if len(self.cache) >= 128:
                    self.cache.clear()
                self.cache[key] = (time.monotonic() + (300 if enrich else 30), record)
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

import io,json,unittest
from urllib.error import HTTPError
from .fintrak import FintrakClient,FintrakError,FintrakRateLimit

class Opener:
    def __init__(self,payload): self.payload=payload
    def open(self,request,timeout):
        self.request=request
        self.timeout=timeout
        if isinstance(self.payload,Exception): raise self.payload
        return io.BytesIO(json.dumps(self.payload).encode())

class FintrakTests(unittest.TestCase):
    def test_rate_limit_blocks_repeated_requests_during_retry_window(self):
        from unittest.mock import patch
        from . import fintrak
        error=HTTPError('http://example.test',429,'secret',{'Retry-After':'120'},None)
        opener=Opener(error)
        client=FintrakClient('http://example.test','fictional-secret',opener)
        with patch.object(fintrak,'_RETRY_AT',0):
            with self.assertRaises(FintrakRateLimit) as result: client.customer('TEST')
            self.assertEqual(result.exception.retry_after,120)
            opener.payload={'success':True,'data':[]}
            with self.assertRaises(FintrakRateLimit): client.customer('TEST')

    def test_list_accounts_preserves_pagination_and_validates_metadata(self):
        opener=Opener({'success':True,'data':[],'totalCount':100,'page':2,'pageSize':25})
        client=FintrakClient('http://example.test','fictional-secret',opener)
        self.assertEqual(client.list_accounts(2,25)['totalCount'],100)
        self.assertTrue(opener.request.full_url.endswith('/api/fintrak/accounts?page=2&pageSize=25'))
        for field,value in [('totalCount',True),('page',1),('pageSize',100)]:
            original=opener.payload[field]
            opener.payload[field]=value
            with self.assertRaises(FintrakError): client.list_accounts(2,25)
            opener.payload[field]=original
        with self.assertRaises(ValueError): client.list_accounts(1,101)

    def test_private_header_and_encoded_code(self):
        opener=Opener({'success':True,'data':[],'count':0})
        client=FintrakClient('http://example.test','fictional-secret',opener)
        self.assertEqual(client.customer('00/12'),[])
        self.assertTrue(opener.request.full_url.endswith('/api/fintrak/customers/00%2F12'))
        self.assertEqual(opener.request.get_header('X-api-key'),'fictional-secret')
        client.customer_summary('00/12')
        self.assertTrue(opener.request.full_url.endswith('/api/fintrak/customers/00%2F12/summary'))
        client.accounts('0012 &')
        self.assertIn('customerCode=0012+%26',opener.request.full_url)
        client.account_lookup('0012345678')
        self.assertTrue(opener.request.full_url.endswith('/api/fintrak/accountLookup?accountNumber=0012345678'))
        self.assertEqual(opener.request.get_method(),'GET')
        self.assertEqual(opener.timeout,10)

    def test_invalid_envelope_and_code(self):
        client=FintrakClient('http://example.test','fictional-secret',Opener({'success':False,'data':[]}))
        with self.assertRaises(FintrakError): client.customer('test')
        with self.assertRaises(FintrakError): client.customer('')

    def test_errors_never_include_key_or_upstream_body(self):
        error=HTTPError('http://example.test',403,'fictional-secret',{},None)
        client=FintrakClient('http://example.test','fictional-secret',Opener(error))
        with self.assertRaises(FintrakError) as result: client.customer('test')
        self.assertNotIn('fictional-secret',str(result.exception))

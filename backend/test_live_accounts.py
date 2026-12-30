import unittest
from .live_accounts import LiveAccountService,AccountLookupRepository,merge_api_fields,balance_tone
from .fintrak import FintrakError
from .activity import identity

class FakeClient:
    def __init__(self): self.calls=[]; self.rows=[{'ProductAcctNo':'0000000123','AccountName':'Fictional Customer','CCode':'TEST01','CMphone':'00000000000','CPEmail':'fictional@example.com','CTID':'never expose','CustomerPic':'never expose'}]
    def account_lookup(self,account): self.calls.append(account); return self.rows if account=='0000000123' else []
    def customer(self,code): return [{'CCode':code,'CNOEmployer':'Fictional Employer','CEmployAddress':'Fictional Office','CustomerSign':'never expose'}]
    def customer_summary(self,code): return []
    def accounts(self,code): return [{'ProductAcctNo':'0000000123','CustCode':code,'ProductName':'Fictional savings','Balance':0,'Currency':'NGN','ApprovedBy':'never expose'}]
    def list_accounts(self,page,page_size):
        return {'data':[{'customerName':'Fictional Customer','customerCode':'TEST01','accountNumber':'0000000123','privateField':'never expose'}], 'totalCount':51,'page':page,'pageSize':page_size}

class FakeLocal:
    def search(self,*args): return {'source':'local','items':[],'total':0}
    def get(self,id): return {'id':id}

class LiveAccountTests(unittest.TestCase):
    def test_balance_colour_uses_sign_and_leaves_unknown_neutral(self):
        for value in ('-1','-0.01','-1,234.56'):
            self.assertEqual(balance_tone(value),'negative')
        for value in (0,'0.00','123.45','1,234.56','-0.00'):
            self.assertEqual(balance_tone(value),'nonnegative')
        for value in (None,'','NULL','N/A','NaN','Infinity','1,2','NGN -100'):
            self.assertEqual(balance_tone(value),'unknown')

    def test_missing_fields_merge_across_all_matched_api_sources(self):
        result=merge_api_fields(
            {'CMphone':'N/A','CHPhone':' customer home ','CNOEmployer':'Employer','CTID':'never expose'},
            {'CMphone':'account mobile','CCOResidence':'account residence','ProductName':'Account product','CPEmail':'account@example.test'},
            {'Email':'casa@example.test','CEmployAddress':'CASA employer office','Balance':0,'Currency':'NAIRA','CustomerPic':'never expose'})
        self.assertEqual(result['homePhone'],'customer home')
        self.assertEqual(result['mobilePhone'],'account mobile')
        self.assertEqual(result['address'],'account residence')
        self.assertEqual(result['office'],'CASA employer office')
        self.assertEqual(result['email'],'account@example.test')
        self.assertEqual(result['productName'],'Account product')
        self.assertEqual(result['balance'],'0')
        self.assertEqual(result['apiFieldSources']['office'],'CASA API')
        self.assertNotIn('CTID',result)
        self.assertNotIn('CustomerPic',result)

    def test_alternate_addresses_are_separate_from_residence(self):
        result=merge_api_fields({'CorrespondenceAddr':'Mailing only','RegisteredOffice':'Company office','CofPhone':'work phone'}, {}, {})
        self.assertEqual(result['address'],'')
        self.assertEqual(result['correspondenceAddress'],'Mailing only')
        self.assertEqual(result['registeredOffice'],'Company office')
        self.assertEqual(result['workPhone'],'work phone')

    def setUp(self):
        self.client=FakeClient(); self.service=LiveAccountService(lambda:self.client); self.repo=AccountLookupRepository(FakeLocal(),self.service)
    def test_account_search_preserves_zeros_and_excludes_private_fields(self):
        data=self.repo.search('0000000123',1,25)
        self.assertEqual(self.client.calls,['0000000123'])
        self.assertEqual(data['total'],1)
        self.assertEqual(data['items'][0]['account'],'0000000123')
        self.assertNotIn('CTID',data['items'][0])
        self.assertNotIn('email',data['items'][0])
        self.assertEqual(data['items'][0]['status'],'Not provided')
    def test_details_enrich_only_approved_fields(self):
        result=self.repo.get('ft-0000000123')
        self.assertEqual(result['employer'],'Fictional Employer')
        self.assertEqual(result['office'],'Fictional Office')
        self.assertNotIn('CustomerSign',result)
        self.assertNotIn('CTID',result)
        self.assertEqual(result['balance'],'0')
        self.assertEqual(result['productName'],'Fictional savings')
        self.assertNotIn('ApprovedBy',result)

    def test_casa_ignores_other_accounts_and_rejects_identity_conflicts(self):
        self.client.accounts=lambda code: [{'ProductAcctNo':'999','CustCode':code,'Balance':999}]
        self.assertEqual(self.repo.get('ft-0000000123')['balance'],'')
        self.service.cache.clear()
        self.service.customer_cache.clear()
        self.client.accounts=lambda code: [{'ProductAcctNo':'0000000123','CustCode':'OTHER','Balance':999}]
        with self.assertRaises(FintrakError): self.repo.get('ft-0000000123')

    def test_summary_fills_missing_fields_and_checks_identity(self):
        self.client.rows[0]['CMphone']=''
        self.client.customer_summary=lambda code: [{'CCode':code,'CMPhone':'summary phone','CCOResidence':'summary residence','CDOB':'never expose'}]
        result=self.repo.get('ft-0000000123')
        self.assertEqual(result['mobilePhone'],'summary phone')
        self.assertEqual(result['address'],'summary residence')
        self.assertEqual(result['apiFieldSources']['mobilePhone'],'Customer summary API')
        self.assertNotIn('CDOB',result)
        self.service.cache.clear();self.service.customer_cache.clear()
        self.client.customer_summary=lambda code: [{'CCode':'WRONG','CMPhone':'wrong phone'}]
        with self.assertRaises(FintrakError): self.repo.get('ft-0000000123')

    def test_list_does_not_wait_for_details_and_uses_completed_cache(self):
        summary_calls=[]
        self.client.customer_summary=lambda code: summary_calls.append(code) or []
        listing=self.service.listing(1,25)
        self.assertFalse(listing['items'][0]['detailsChecked'])
        self.assertEqual(self.client.calls,[])
        self.repo.get('ft-0000000123')
        listing=self.service.listing(1,25)
        self.assertTrue(listing['items'][0]['detailsChecked'])
        self.assertIn('missingFields',listing['items'][0])
        self.repo.get('ft-0000000123')
        self.assertEqual(summary_calls,['TEST01'])
        self.service.cache.clear()
        self.client.account_lookup=lambda account: (_ for _ in ()).throw(FintrakError('Unavailable'))
        failed=self.service.listing(1,25)
        self.assertEqual(failed['total'],51)
        self.assertFalse(failed['items'][0]['detailsChecked'])
        self.assertEqual(len(failed['items']),1)

    def test_listing_uses_recent_cached_page_on_api_outage(self):
        from unittest.mock import patch
        original=self.service.listing(1,25)
        expires,payload=self.service.page_cache[(1,25)]
        self.service.page_cache[(1,25)]=(expires-121,payload)
        self.client.list_accounts=lambda *args: (_ for _ in ()).throw(FintrakError('Unavailable'))
        fallback=self.service.listing(1,25)
        self.assertEqual(fallback['items'],original['items'])
        self.assertIn('previously loaded',fallback['message'])

    def test_listing_never_starts_background_detail_requests(self):
        from unittest.mock import patch
        self.client.account_lookup=lambda account: (_ for _ in ()).throw(AssertionError('No details on table load'))
        with patch('threading.Thread.start') as start:
            self.assertEqual(len(self.service.listing(1,25)['items']),1)
            start.assert_not_called()
    def test_no_result_does_not_fallback_to_local_or_drop_zeros(self):
        self.assertEqual(self.repo.search('123',1,25)['total'],0)
        self.assertEqual(self.repo.search('Fictional',1,25)['source'],'local')
    def test_api_errors_propagate(self):
        self.client.account_lookup=lambda account: (_ for _ in ()).throw(FintrakError('Unavailable'))
        with self.assertRaises(FintrakError):self.repo.search('0000000123',1,25)
    def test_mismatched_and_duplicate_accounts_rejected(self):
        self.client.rows[0]['ProductAcctNo']='123'
        with self.assertRaises(FintrakError):self.service.lookup('0000000123')
        self.client.rows[0]['ProductAcctNo']='0000000123'
        self.client.rows.append(dict(self.client.rows[0]))
        with self.assertRaises(FintrakError):self.service.lookup('0000000123')
    def test_cache_and_comment_identity(self):
        self.service.lookup('0000000123');self.service.lookup('0000000123')
        self.assertEqual(len(self.client.calls),1)
        a=self.repo.get('ft-0000000123')
        b=a|{'id':'ft-0000000999','name':'Corrected customer name','account':'0000000999'}
        self.assertEqual(identity(a),identity(b))
        self.assertNotEqual(identity(a),identity(a|{'source':'spreadsheet'}))

    def test_api_only_without_directory_requires_refresh_without_api_requests(self):
        from unittest.mock import patch
        repo=AccountLookupRepository(service=self.service,directory_path=None)
        with patch.object(self.service,'listing',side_effect=AssertionError('No raw API fallback')), patch.object(self.service,'lookup',side_effect=AssertionError('No per-account search lookups')):
            for query in ('','Fictional Customer','0000000123'):
                for position in ('debit','credit','all'):
                    data=repo.search(query,2,25,position)
                    self.assertEqual(data['page'],2)
                    self.assertEqual(data['total'],0)
                    self.assertEqual(data['items'],[])
                    self.assertEqual(data['source'],'fintrak')
                    self.assertEqual(data['position'],position)
                    self.assertTrue(data['positionFilter'])
                    self.assertTrue(data['searchByName'])
                    self.assertEqual(data['sort'],'highest-debt' if position=='debit' else 'name-asc')
                    self.assertIn('Enable-ApiMode.ps1',data['message'])
                    self.assertIn('Refresh',data['prompt'])
        self.assertIsNone(repo.get('old-spreadsheet-record'))
        self.assertEqual(self.client.calls,[])

    def test_missing_and_unavailable_directory_preserve_requested_controls(self):
        from pathlib import Path
        import sqlite3
        import tempfile
        from unittest.mock import patch
        with tempfile.TemporaryDirectory() as tmp:
            repo=AccountLookupRepository(service=self.service,directory_path=Path(tmp)/'missing.sqlite3')
            missing=repo.search('',1,25,'credit','balance-desc')
            self.assertEqual(missing['sort'],'balance-desc')
            self.assertEqual(missing['position'],'credit')
            self.assertIn('prompt',missing)
            with patch('backend.live_accounts.search_directory',side_effect=sqlite3.OperationalError('Invalid directory schema')), patch.object(self.service,'listing',side_effect=AssertionError('No raw API fallback')):
                unavailable=repo.search('Fictional',1,25,'all','name-desc')
                self.assertEqual(unavailable['sort'],'name-desc')
                self.assertEqual(unavailable['position'],'all')
                self.assertIn('prompt',unavailable)
            self.assertEqual(self.client.calls,[])

    def test_missing_directory_still_rejects_invalid_controls(self):
        repo=AccountLookupRepository(service=self.service,directory_path=None)
        with self.assertRaises(ValueError): repo.search('',1,25,'invalid','name-asc')
        with self.assertRaises(ValueError): repo.search('',1,25,'debit','invalid')

    def test_listing_omits_unnamed_records_and_rejects_invalid_identifiers(self):
        self.client.list_accounts=lambda *args: {'data':[{'customerName':'','accountNumber':'999'}], 'totalCount':1}
        self.assertEqual(self.service.listing(1,25)['items'],[])
        for account in (123,'invalid'):
            self.service.page_cache.clear()
            self.client.list_accounts=lambda *args: {'data':[{'customerName':'Fictional','accountNumber':account,'customerCode':'TEST'}], 'totalCount':1}
            with self.assertRaises(FintrakError): self.service.listing(1,25)

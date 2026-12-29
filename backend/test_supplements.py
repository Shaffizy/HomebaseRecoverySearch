import json
from pathlib import Path
import tempfile
import unittest
from .supplements import apply,build


class Client:
    def list_accounts(self,page,size):
        return {'data':[
            {'customerName':'Fictional Person','customerCode':'TEST','accountNumber':'001'},
            {'customerName':'Fictional Person','customerCode':'TEST','accountNumber':'002'},
            {'customerName':'Shared Name','customerCode':'OTHER1','accountNumber':'003'},
            {'customerName':'Shared Name','customerCode':'OTHER2','accountNumber':'004'}], 'totalCount':4}


class SupplementTests(unittest.TestCase):
    def test_unique_full_name_only_and_duplicate_customers_excluded(self):
        payload,report=build([
            {'name':' Fictional Person ','mobilePhone':'123','status':'In debt'},
            {'name':'Shared Name','mobilePhone':'456'},
            {'name':'Person Fictional','mobilePhone':'789'}],Client())
        self.assertEqual(set(payload['customers']),{'TEST'})
        self.assertEqual(report['ambiguousNames'],1)
        self.assertEqual(report['unmatchedNames'],1)
        self.assertNotIn('status',payload['customers']['TEST']['fields'])
        duplicated,_=build([{'name':'Fictional Person','email':'a'},{'name':'Fictional Person','email':'b'}],Client())
        self.assertEqual(duplicated['customers'],{})

    def test_fill_only_missing_and_require_current_code_and_name(self):
        payload,_=build([{'name':'Fictional Person','mobilePhone':'123','address':'Fictional address','email':'NULL'}],Client())
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'supplements.json'
            path.write_text(json.dumps(payload))
            original={'customerCode':'TEST','name':'Fictional Person','mobilePhone':'API PHONE','address':'','status':'Not provided','balance':'0'}
            result=apply(original,path)
            self.assertEqual(result['mobilePhone'],'API PHONE')
            self.assertEqual(result['address'],'Fictional address')
            self.assertEqual(result['balance'],'0')
            self.assertEqual(result['status'],'Not provided')
            self.assertEqual(result['supplementFields'],['address'])
            self.assertIn('full name',result['supplementNote'])
            self.assertEqual(original['address'],'')
            self.assertNotIn('supplementFields',apply(original|{'name':'Different Person'},path))
            self.assertNotIn('supplementFields',apply(original|{'customerCode':'OTHER'},path))

    def test_incomplete_upstream_pagination_cancels_import(self):
        class Broken:
            def list_accounts(self,*args): return {'data':[],'totalCount':1}
        with self.assertRaises(RuntimeError): build([],Broken())

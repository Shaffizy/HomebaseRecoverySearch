from pathlib import Path
import sqlite3
import tempfile
import unittest
from unittest.mock import patch
from .account_directory import refresh,search
from .fintrak import FintrakError
from .live_accounts import AccountLookupRepository,LiveAccountService


class DirectoryClient:
    def __init__(self): self.calls=[]
    def list_accounts(self,page,size):
        self.calls.append((page,size))
        return {'totalCount':3,'data':[
            {'accountNumber':'0000000001','customerName':'Ada Okafor','customerCode':'TEST1','privateField':'excluded'},
            {'accountNumber':'0000000002','customerName':'Okafor Ada','customerCode':'TEST2'},
            {'accountNumber':'0000000003','customerName':'Adanna Bello','customerCode':'TEST3'}]}


class DirectoryTests(unittest.TestCase):
    def test_name_account_search_and_pagination_need_no_details(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            client=DirectoryClient()
            self.assertEqual(refresh(client,path)['accounts'],3)
            self.assertEqual(search('  OKAFOR ada ',1,25,path)['total'],2)
            self.assertEqual(search('0000000001',1,25,path)['items'][0]['account'],'0000000001')
            self.assertEqual(search("' OR 1=1 --",1,25,path)['total'],0)
            self.assertNotIn('privateField',search('ada',1,25,path)['items'][0])
            service=LiveAccountService(lambda: (_ for _ in ()).throw(AssertionError('No API search calls')))
            repository=AccountLookupRepository(service=service,directory_path=path)
            self.assertEqual(repository.search('Ada',1,1)['total'],3)
            self.assertEqual(len(repository.search('Ada',2,1)['items']),1)

    def test_failed_refresh_preserves_previous_snapshot(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(DirectoryClient(),path)
            class Broken:
                def list_accounts(self,*args): return {'totalCount':1,'data':[]}
            with self.assertRaises(FintrakError): refresh(Broken(),path)
            self.assertEqual(search('Ada',1,25,path)['total'],3)
            self.assertFalse(path.with_name('directory.pending.sqlite3').exists())

    def test_identical_join_duplicates_are_collapsed_and_ambiguous_accounts_excluded(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            class Duplicates(DirectoryClient):
                def list_accounts(self,*args):
                    payload=super().list_accounts(*args)
                    payload['data'].append(dict(payload['data'][0]))
                    payload['totalCount']=4
                    return payload
            self.assertEqual(refresh(Duplicates(),path)['identicalDuplicateRows'],1)
            self.assertEqual(search('Ada',1,25,path)['total'],3)
            class Conflict(Duplicates):
                def list_accounts(self,*args):
                    payload=super().list_accounts(*args)
                    payload['data'][-1]['customerCode']='OTHER'
                    return payload
            self.assertEqual(refresh(Conflict(),path)['ambiguousAccountsExcludedFromSearch'],1)
            self.assertEqual(search('Ada',1,25,path)['total'],2)
            self.assertEqual(search('0000000001',1,25,path)['total'],0)

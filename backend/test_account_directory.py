from pathlib import Path
import sqlite3
from contextlib import closing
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
            {'accountNumber':'0000000001','customerName':'Ada Okafor','customerCode':'TEST1','privateField':'excluded','accountBalance':-100},
            {'accountNumber':'0000000002','customerName':'Okafor Ada','customerCode':'TEST2','accountBalance':0},
            {'accountNumber':'0000000003','customerName':'Adanna Bello','customerCode':'TEST3','accountBalance':100}]}


class DirectoryTests(unittest.TestCase):
    def test_highest_debt_is_only_effective_for_debit_accounts(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(DirectoryClient(),path)
            debit=search('',1,25,path,'debit','highest-debt')
            self.assertEqual(debit['sort'],'highest-debt')
            for position in ('credit','all'):
                result=search('',1,25,path,position,'highest-debt')
                expected=search('',1,25,path,position,'name-asc')
                self.assertEqual(result['sort'],'name-asc')
                self.assertEqual(result['items'],expected['items'])

    def test_conflicting_duplicate_balances_preserve_previous_directory(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(DirectoryClient(),path)
            class ConflictingBalance(DirectoryClient):
                def list_accounts(self,*args):
                    payload=super().list_accounts(*args)
                    duplicate=dict(payload['data'][0],accountBalance=-999)
                    payload['data'].append(duplicate)
                    payload['totalCount']=4
                    return payload
            with self.assertRaises(FintrakError): refresh(ConflictingBalance(),path)
            self.assertEqual(search('0000000001',1,25,path,'all')['items'][0]['balance'],'-100')
    def test_debit_amount_sorts_by_amount_owed_not_signed_balance(self):
        class Debtors:
            def list_accounts(self,*args):
                return {'totalCount':3,'data':[{'accountNumber':f'{i:010d}','customerCode':f'TEST{i}',
                    'customerName':f'Fictional Person {i}','accountBalance':amount}
                    for i,amount in enumerate((-1000,-10,-100),1)]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(Debtors(),path)
            low=search('',1,25,path,'debit','balance-asc')
            high=search('',1,25,path,'debit','balance-desc')
            self.assertEqual([row['balance'] for row in low['items']],['-10','-100','-1000'])
            self.assertEqual([row['balance'] for row in high['items']],['-1000','-100','-10'])
    def test_highest_debt_first_uses_exact_decimal_ranking_and_stable_pages(self):
        class Debtors:
            def list_accounts(self,*args):
                balances=['-1','-10000000000000000.01','-10000000000000000.02','-50']
                return {'totalCount':4,'data':[{'accountNumber':f'{i:010d}','customerCode':f'TEST{i}',
                    'customerName':f'Fictional Person {i}','accountBalance':value} for i,value in enumerate(balances,1)]}
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(Debtors(),path)
            first=search('',1,2,path,'debit')
            second=search('',2,2,path,'debit')
            self.assertEqual([r['account'] for r in first['items']+second['items']],['0000000003','0000000002','0000000004','0000000001'])
            self.assertEqual(search('Fictional',1,25,path,'debit')['items'][0]['account'],'0000000003')
            with closing(sqlite3.connect(path)) as db:
                columns={row[1] for row in db.execute('PRAGMA table_info(accounts)')}
            self.assertNotIn('accountBalance',columns)
            self.assertIn('debt_rank',columns)
            self.assertIn('balance_amount',columns)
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
            self.assertEqual(repository.search('Ada',1,1,'all')['total'],3)
            self.assertEqual(len(repository.search('Ada',2,1,'all')['items']),1)

    def test_debit_default_credit_zero_and_formatted_balances(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(DirectoryClient(),path)
            service=LiveAccountService(lambda: (_ for _ in ()).throw(AssertionError('No detail API on list')))
            repository=AccountLookupRepository(service=service,directory_path=path)
            debit=repository.search('',1,25)
            self.assertEqual(debit['total'],1)
            self.assertEqual(debit['items'][0]['accountPosition'],'Debit')
            self.assertEqual(debit['items'][0]['balanceDisplay'],'-100.00')
            self.assertEqual(debit['items'][0]['balance'],'-100')
            credit=repository.search('',1,25,'credit')
            self.assertEqual(credit['total'],2)
            self.assertTrue(all(row['accountPosition']=='Credit' for row in credit['items']))
            self.assertEqual(repository.search('',1,25,'all')['total'],3)
            for row in debit['items']+credit['items']:
                self.assertIn('balance',row)
                self.assertIsInstance(row['balanceDisplay'],str)
                self.assertNotIn('accountBalance',row)
            with self.assertRaises(ValueError): repository.search('',1,25,'invalid')

    def test_sort_options_and_formatted_zero_remain_stable_across_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(DirectoryClient(),path)
            expectations={
                'name-asc':['0000000001','0000000003','0000000002'],
                'name-desc':['0000000002','0000000003','0000000001'],
                'balance-asc':['0000000001','0000000002','0000000003'],
                'balance-desc':['0000000003','0000000002','0000000001'],
                'account-asc':['0000000001','0000000002','0000000003'],
                'account-desc':['0000000003','0000000002','0000000001'],
            }
            for sort,expected in expectations.items():
                first=search('',1,2,path,'all',sort)
                second=search('',2,2,path,'all',sort)
                self.assertEqual([r['account'] for r in first['items']+second['items']],expected)
            zero=search('0000000002',1,25,path,'all')['items'][0]
            self.assertEqual(zero['balanceDisplay'],'0.00')
            with self.assertRaises(ValueError): search('',1,25,path,'all','name;DROP TABLE accounts')

    def test_missing_balance_is_unverified_in_all_and_not_assumed_credit(self):
        class Missing(DirectoryClient):
            def list_accounts(self,*args):
                payload=super().list_accounts(*args)
                payload['data'][-1]['accountBalance']=None
                return payload
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'directory.sqlite3'
            refresh(Missing(),path)
            self.assertEqual(search('',1,25,path,'credit')['total'],1)
            all_rows=search('',1,25,path,'all')
            self.assertEqual(all_rows['total'],3)
            self.assertEqual(sum(row['accountPosition']=='Unverified' for row in all_rows['items']),1)
            self.assertTrue(all_rows['asOf'])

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

import json
import os
from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from time import perf_counter
from urllib.error import HTTPError
from urllib.request import urlopen
from backend.repository import SqlRepository, normalize, account_key, FIELDS, completeness


class SearchTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.path = Path(self.temp.name) / 'test.sqlite3'
        with closing(sqlite3.connect(self.path)) as target, target:
            columns = list(FIELDS) + ['search_name', 'account_key']
            target.execute('CREATE TABLE borrowers (' + ', '.join(column + ' TEXT' for column in columns) + ')')
            names = [('a', 'Ada Okafor', '0000123'), ('b', 'Ada Okafor Chika', '00001234'), ('c', 'Okafor Ada', ''), ('d', 'Adanna Okafor', ''), ('e', 'Éva-Marie Bello', ''), ('f', 'Ada Okafor', '')]
            for id, name, account in names:
                target.execute('INSERT INTO borrowers (id,name,account,search_name,account_key) VALUES (?,?,?,?,?)', (id,name,account,' '+normalize(name),account_key(account)))
        self.repo = SqlRepository(self.path)

    def tearDown(self):
        self.temp.cleanup()

    def test_completeness_groups_alternative_contacts(self):
        record = {'name': 'Fictional Company Ltd', 'mobilePhone': '00000000000',
                  'otherEmail': 'demo@example.com', 'address': 'Demo residence',
                  'employer': 'Demo employer', 'office': 'Demo office'}
        self.assertFalse(completeness(record)['isIncomplete'])
        record['mobilePhone'] = 'NULL'
        record['address'] = ''
        self.assertEqual(completeness(record)['missingFields'], ['Phone number', 'Residential address'])

    def test_imported_contacts_do_not_imply_debt(self):
        self.assertTrue(all(row['status']=='Not verified' for row in self.repo.search('',1,25)['items']))
        self.assertEqual(self.repo.get('a')['status'],'Not verified')

    def test_review_exclusions_apply_to_counts_search_and_direct_details(self):
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('CREATE TABLE borrower_exclusions (borrower_id TEXT, borrower_name TEXT)')
            db.execute('INSERT INTO borrower_exclusions VALUES (?,?)',('a','Ada Okafor'))
        self.assertEqual(self.repo.search('',1,25)['total'],5)
        self.assertIsNone(self.repo.get('a'))
        self.assertNotIn('a',[row['id'] for row in self.repo.search('Ada',1,25)['items']])
        with closing(sqlite3.connect(self.path)) as db, db:
            db.execute('UPDATE borrower_exclusions SET borrower_name=?',('Different name',))
        self.assertIsNotNone(self.repo.get('a'))

    def test_exact_name_ranks_first_and_preserves_duplicates(self):
        result = self.repo.search('ada okafor', 1, 25)
        self.assertEqual([v['id'] for v in result['items'][:2]], ['a','f'])
        self.assertEqual(result['total'], 5)

    def test_reordered_tokens_and_whitespace(self):
        self.assertEqual(self.repo.search(' OKAFOR   ADA ',1,25)['total'],5)

    def test_word_start_avoids_middle_of_word(self):
        self.assertEqual(self.repo.search('danna',1,25)['total'],0)

    def test_accents_and_punctuation(self):
        self.assertEqual(self.repo.search('eva mar bel',1,25)['items'][0]['id'],'e')

    def test_exact_account_before_prefix_retains_zeros(self):
        self.assertEqual([v['id'] for v in self.repo.search('0000-123',1,25)['items']],['a','b'])

    def test_sql_injection_and_wildcards_are_not_match_all(self):
        for query in ["' OR 1=1 --", '%', '_', '[']:
            self.assertEqual(self.repo.search(query,1,25)['total'],0)

    def test_pagination_stable_without_overlap(self):
        a=self.repo.search('',1,2); b=self.repo.search('',2,2)
        self.assertEqual(a['total'],6)
        self.assertFalse({x['id'] for x in a['items']} & {x['id'] for x in b['items']})

    def test_detail_missing_and_contact_contract(self):
        self.assertIsNone(self.repo.get('missing'))
        self.assertIn('mobilePhone',self.repo.get('a'))


@unittest.skipUnless(os.environ.get('RUN_LIVE_API_TESTS') == '1', 'Requires the local server and imported workbook')
class ApiTests(unittest.TestCase):
    def test_live_endpoints_and_privacy(self):
        base='http://127.0.0.1:8012'
        with urlopen(base+'/api/borrowers') as response:
            data=json.load(response)
            self.assertEqual(response.headers['Cache-Control'],'no-store')
        self.assertEqual(data['total'],0)
        self.assertEqual(data['items'],[])
        self.assertIn('prompt',data)
        for path, status in [('/api/borrowers?page=0',400),('/api/borrowers?pageSize=1000',400),('/api/borrowers?page=bad',400),('/api/borrowers/unknown',404),('/private/recovery.sqlite3',404),('/private-borrowers.js',404),('/../README.md',404)]:
            with self.assertRaises(HTTPError) as raised:
                urlopen(base+path)
            self.assertEqual(raised.exception.code,status)

    def test_real_data_query_latency(self):
        repo=SqlRepository()
        started=perf_counter()
        for _ in range(20): repo.search('ada',1,25)
        elapsed=(perf_counter()-started)/20
        print(f'Local mean search time: {elapsed*1000:.1f} ms (20 runs)')
        self.assertLess(elapsed,1)


if __name__ == '__main__':
    unittest.main()

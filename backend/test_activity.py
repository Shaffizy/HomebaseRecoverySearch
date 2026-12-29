import tempfile
import unittest
from pathlib import Path
from uuid import uuid4
from . import activity

class ActivityTests(unittest.TestCase):
    def test_persistence_isolation_idempotency_and_history_pages(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'activity.sqlite3'
            borrower={'id':'fictional-a','name':'Test Person','account':''}
            other={'id':'fictional-b','name':'Other Person','account':''}
            request=str(uuid4())
            first=activity.add(borrower,'Officer Test','Called; follow up next week.',request,path)
            self.assertEqual(activity.add(borrower,'Officer Test','Called; follow up next week.',request,path),first)
            self.assertEqual(len(activity.listing(borrower,path=path)['items']),1)
            self.assertEqual(activity.listing(other,path=path)['items'],[])
            self.assertEqual(activity.listing(borrower|{'name':'Reassigned Person'},path=path)['items'],[])
            with self.assertRaises(ValueError):
                activity.add(borrower,'Officer Test','Changed content',request,path)
            for i in range(30): activity.add(borrower,'Officer Test',f'Activity {i}',str(uuid4()),path)
            page=activity.listing(borrower,path=path)
            older=activity.listing(borrower,page['nextBefore'],path)
            self.assertEqual(len(page['items']),25)
            self.assertEqual(len(older['items']),6)
            self.assertFalse({v['id'] for v in page['items']} & {v['id'] for v in older['items']})
            self.assertTrue(first['createdAt'].endswith('+00:00'))

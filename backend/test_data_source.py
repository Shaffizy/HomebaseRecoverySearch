import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from .data_source import select, selected_source
from .repository import SqlRepository, get_repository


class DataSourceTests(unittest.TestCase):
    def test_private_selection_overrides_environment_and_preserves_comments(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'data-source.json'
            comments=Path(tmp)/'activity.sqlite3'
            comments.write_bytes(b'existing comments')
            with patch('backend.repository.SqlRepository.search',return_value={'total':4}):
                self.assertEqual(select('sqlite',path,Path(tmp)/'contacts.sqlite3')['borrowers'],4)
            with patch.dict('os.environ',{'RECOVERY_SOURCE':'api'}):
                self.assertEqual(selected_source(path),'sqlite')
            self.assertEqual(comments.read_bytes(),b'existing comments')
            self.assertEqual(select('api',path)['source'],'api')
            self.assertEqual(selected_source(path),'api')

    def test_failed_import_validation_keeps_previous_selection(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'data-source.json'
            path.write_text(json.dumps({'source':'api'}))
            with self.assertRaises(Exception): select('sqlite',path,Path(tmp)/'missing.sqlite3')
            self.assertEqual(selected_source(path),'api')

    def test_excel_mode_never_wraps_repository_in_live_api(self):
        with patch('backend.data_source.selected_source',return_value='sqlite'), patch.dict('os.environ',{'RECOVERY_LIVE_ACCOUNTS':'1'}), patch('backend.fintrak.configured_client',side_effect=AssertionError('API must not be called')):
            repository=get_repository()
            self.assertIsInstance(repository,SqlRepository)

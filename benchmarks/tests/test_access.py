import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from planner import credentials


class ModelAccess(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / 'api.txt'
        self.path.write_text('sk-unit\nbase_url = "https://file.invalid/v1"\n')

    @patch.dict(os.environ, {}, clear=True)
    def test_local_file(self):
        self.assertEqual(credentials(self.path), ('sk-unit', 'https://file.invalid/v1'))

    @patch.dict(os.environ, {'TOPOJEV_BASE_URL': 'https://env.invalid/v1/'}, clear=True)
    def test_incomplete_pair_never_uses_file_key(self):
        with self.assertRaises(ValueError):
            credentials(self.path)

    @patch.dict(os.environ, {'TOPOJEV_BASE_URL': 'https://env.invalid/v1/',
                             'TOPOJEV_API_KEY': 'dummy'}, clear=True)
    def test_env_precedence(self):
        self.assertEqual(credentials(self.path), ('dummy', 'https://env.invalid/v1'))

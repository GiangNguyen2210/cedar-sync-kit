import unittest
from main import upload_config, safe_error

class DebugRegression(unittest.TestCase):
    # Verify chunk size stays within the provider limit.
    def test_chunk_size_within_provider_limit(self):
        self.assertLessEqual(upload_config('a.md')['chunking_config']['white_space_config']['max_tokens_per_chunk'], 512)
    # Verify error logging preserves status while redacting credentials.
    def test_error_redaction(self):
        import os
        from unittest.mock import patch
        class Error(Exception):
            code = 400
        with patch.dict(os.environ, {'GEMINI_API_KEY': 'secret-value'}):
            result = safe_error(Error('invalid key=abc secret-value Bearer abcdef'))
        self.assertEqual(result['http_status'], 400)
        self.assertNotIn('secret-value', result['message'])
        self.assertNotIn('key=abc ', result['message'])

class RecoveryRegression(unittest.TestCase):
    # Verify recovery rejects nonempty stores and leaves committed fields unchanged.
    def test_refuses_nonempty_store_and_preserves_committed_data(self):
        import sqlite3
        from main import State
        from reconcile_pending import clear_pending, EXPECTED, ID
        import tempfile
        from pathlib import Path
        with tempfile.TemporaryDirectory() as directory:
            state = State(Path(directory) / 'state.db')
            state.pending(ID, 'pending-hash')
            with self.assertRaises(RuntimeError):
                clear_pending(state.db, EXPECTED, ['remote-document'])
            self.assertEqual(state.row(ID)[4], 'uploading')
            clear_pending(state.db, EXPECTED, [])
            self.assertIsNone(state.row(ID)[4])
            self.assertIsNone(state.row(ID)[0])
            state.db.close()

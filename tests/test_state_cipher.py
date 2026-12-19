import os
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from cryptography.fernet import Fernet, InvalidToken
from scripts.state_cipher import transform

class StateCipherTests(unittest.TestCase):
    # Verify encrypted snapshots preserve pending state and reject tampering.
    def test_roundtrip_pending_state_and_tamper_rejected(self):
        with tempfile.TemporaryDirectory() as directory:
            base = Path(directory)
            source = base / 'source.db'
            db = sqlite3.connect(source)
            db.execute('CREATE TABLE pending (phase TEXT)')
            db.execute("INSERT INTO pending VALUES ('uploading')")
            db.commit()
            db.close()
            with patch.dict(os.environ, {'SYNC_STATE_KEY': Fernet.generate_key().decode()}):
                transform('encrypt', source, base / 'state.enc')
                self.assertNotIn(b'SQLite format', (base / 'state.enc').read_bytes())
                transform('decrypt', base / 'state.enc', base / 'restored.db')
                db = sqlite3.connect(base / 'restored.db')
                self.assertEqual(db.execute('SELECT phase FROM pending').fetchone()[0], 'uploading')
                db.close()
                data = bytearray((base / 'state.enc').read_bytes())
                data[20] = ord('A') if data[20] != ord('A') else ord('B')
                (base / 'bad.enc').write_bytes(data)
                with self.assertRaises(InvalidToken):
                    transform('decrypt', base / 'bad.enc', base / 'bad.db')
                self.assertFalse((base / 'bad.db').exists())

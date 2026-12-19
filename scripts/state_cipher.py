"""Authenticated encryption of SQLite snapshots. Key only from SYNC_STATE_KEY."""
import argparse
import os
from pathlib import Path
import sqlite3
import tempfile
from cryptography.fernet import Fernet
from main import validate_existing_state

STORE = 'fileSearchStores/supportcorpus-ohechzol9lfz'

def transform(action, source, destination):
    cipher = Fernet(os.environ['SYNC_STATE_KEY'].encode('ascii'))
    if destination.exists():
        raise RuntimeError('Destination exists; refuse overwrite')
    destination.parent.mkdir(parents=True, exist_ok=True)
    if action == 'encrypt':
        # Snapshot supports pending operations too; they must survive failed runs.
        reader = sqlite3.connect(source.resolve().as_uri() + '?mode=ro', uri=True)
        try:
            with tempfile.TemporaryDirectory() as directory:
                snapshot = Path(directory) / 'snapshot.db'
                writer = sqlite3.connect(snapshot)
                try:
                    reader.backup(writer)
                finally:
                    writer.close()
                payload = cipher.encrypt(snapshot.read_bytes())
        finally:
            reader.close()
    else:
        payload = cipher.decrypt(source.read_bytes())
    temporary = destination.with_suffix('.tmp')
    temporary.write_bytes(payload)
    temporary.replace(destination)

if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('action', choices=['encrypt', 'decrypt', 'validate'])
    parser.add_argument('source', type=Path)
    parser.add_argument('destination', nargs='?', type=Path)
    args = parser.parse_args()
    if args.action == 'validate':
        print('Committed documents:', validate_existing_state(args.source, STORE))
    else:
        if args.destination is None:
            parser.error('destination required')
        transform(args.action, args.source, args.destination)

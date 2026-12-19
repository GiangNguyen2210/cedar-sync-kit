"""Inspect empty-store recovery; --apply changes only one uncommitted local row. No upload."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
from datetime import datetime, timezone
from main import Gemini, safe_error

EXPECTED = 'fileSearchStores/supportcorpus-ohechzol9lfz'
ID = '360051014713'

# Clear only the expected uncommitted upload when the store is empty.
def clear_pending(connection, store, documents):
    if store != EXPECTED or documents:
        raise RuntimeError('Refusing recovery: store differs or remote documents exist')
    row = connection.execute('SELECT hash,document,pending_hash,pending_document,phase FROM articles WHERE id=?', (ID,)).fetchone()
    if not row or row[0] is not None or row[1] is not None or row[3] is not None or row[4] != 'uploading':
        raise RuntimeError('Refusing recovery: row is not the expected uncommitted initial upload')
    connection.execute("UPDATE articles SET pending_hash=NULL,phase=NULL WHERE id=? AND phase='uploading'", (ID,))
    connection.commit()


# Inspect recovery and apply it only after confirmation and backup.
def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--apply', action='store_true')
    parser.add_argument('--confirmed-no-inflight-upload', action='store_true')
    args = parser.parse_args()
    if os.getenv('CONFIRMED_FREE_TIER') != 'true' or os.getenv('GEMINI_STORE_NAME') != EXPECTED:
        raise RuntimeError('Expected Free Tier confirmation and exact existing corpus store')
    directory = Path(os.getenv('DATA_DIR', 'data'))
    if (directory / 'run.lock').exists():
        raise RuntimeError('Sync lock exists; do not reconcile during sync')
    provider = Gemini(EXPECTED)
    docs = list(provider.client.file_search_stores.documents.list(parent=EXPECTED))
    store = provider.client.file_search_stores.get(name=EXPECTED)
    if any(int(getattr(store, key, 0) or 0) for key in ('active_documents_count', 'pending_documents_count', 'failed_documents_count')):
        raise RuntimeError('Store counters are nonzero; manual reconciliation required')
    connection = sqlite3.connect(f'file:{(directory / "sync.sqlite3").resolve().as_posix()}?mode=rw', uri=True)
    try:
        mapped = connection.execute("SELECT value FROM settings WHERE key='store'").fetchone()
        if not mapped or mapped[0] != EXPECTED:
            raise RuntimeError('Database store mapping differs')
        row = connection.execute('SELECT id,phase FROM articles WHERE id=?', (ID,)).fetchone()
        print(json.dumps({'store': EXPECTED, 'remote_documents': len(docs), 'pending_row': row, 'applied': False}))
        if args.apply:
            if not args.confirmed_no_inflight_upload:
                raise RuntimeError('Confirm original upload finished with rejection and no upload remains in flight')
            stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
            backup = sqlite3.connect(directory / ('sync-before-reconcile-' + stamp + '.sqlite3'))
            try:
                connection.backup(backup)
            finally:
                backup.close()
            clear_pending(connection, EXPECTED, docs)
            print('Cleared only uncommitted pending hash/phase. No upload performed; committed data retained.')
    finally:
        connection.close()

if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps(safe_error(exc)))
        raise SystemExit(1)

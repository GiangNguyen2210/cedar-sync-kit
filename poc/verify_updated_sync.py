"""Live update check: reuses only recorded temporary PoC store, never corpus."""
import argparse
import json
import os
from pathlib import Path
import sqlite3
import sys
import time
from datetime import datetime, timezone

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from main import State, Gemini, digest, sync_one, safe_error

ROOT = Path(__file__).resolve().parents[1]
WORK = ROOT / 'data' / 'update-verification'
EVIDENCE = ROOT / 'evidence' / 'updated-sync.json'


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('--confirmed-free-tier', action='store_true')
    args = parser.parse_args()
    if not args.confirmed_free_tier:
        raise RuntimeError('Confirm PoC project is Free Tier with billing disabled')
    probe = json.loads((ROOT / 'poc' / 'probe-state.json').read_text(encoding='utf-8-sig'))
    store = probe['store']
    if not store.startswith('fileSearchStores/p02probe') or probe.get('cleaned'):
        raise RuntimeError('Expected existing temporary PoC store; refusing another store')
    if WORK.exists():
        raise RuntimeError('Verification was already attempted; inspect its evidence/state before another run')
    corpus_path = ROOT / 'data' / 'sync.sqlite3'
    def corpus_snapshot():
        if not corpus_path.exists():
            return None
        connection = sqlite3.connect(f'file:{corpus_path.as_posix()}?mode=ro', uri=True)
        try:
            return digest('\n'.join(connection.iterdump()))
        finally:
            connection.close()
    before = corpus_snapshot()
    provider = Gemini(store)
    # Reuse original fixture as version 1; seed ONLY isolated verification state.
    documents = list(provider.client.file_search_stores.documents.list(parent=store))
    expected = probe['operation'].split('/upload/operations/')[-1]
    originals = [d for d in documents if d.name.endswith('/documents/' + expected)]
    if len(documents) != 1 or len(originals) != 1:
        raise RuntimeError('PoC contents differ from expected single fixture; manual inspection required')
    original = originals[0]
    if str(original.state).split('.')[-1] != 'STATE_ACTIVE':
        raise RuntimeError('Original fixture is not active')
    fixture = ROOT / 'poc' / 'fixture.md'
    text1 = fixture.read_text(encoding='utf-8')
    if probe['marker'] not in text1:
        raise RuntimeError('Local fixture differs from original probe')
    WORK.mkdir(parents=True)
    state = State(WORK / 'sync.sqlite3')
    report = {'status': 'FAIL', 'timestamp': datetime.now(timezone.utc).isoformat(),
              'store': store, 'original_document': original.name,
              'corpus_snapshot_before': before}
    try:
        state.db.execute("INSERT INTO settings VALUES ('store',?)", (store,))
        state.pending('synthetic-update', digest(text1))
        state.uploaded('synthetic-update', original.name)
        state.commit('synthetic-update')
        text2 = text1 + '\nVersion 2 verification: the synthetic display colour is violet.\n'
        path = WORK / 'synthetic-update-v2.md'
        path.write_text(text2, encoding='utf-8')
        report['old_hash'] = digest(text1)
        report['expected_new_hash'] = digest(text2)
        result = sync_one(state, provider, 'synthetic-update', text2, path)
        row = state.row('synthetic-update')
        report.update(result=result, committed_hash=row[0], new_document=row[1], pending_phase=row[4])
        new = provider.client.file_search_stores.documents.get(name=row[1])
        report['new_document_state'] = str(new.state)
        # Bounded read-only polling for old version disappearance; never upload again.
        deadline = time.monotonic() + 60
        while True:
            names = [d.name for d in provider.client.file_search_stores.documents.list(parent=store)]
            if original.name not in names or time.monotonic() >= deadline:
                break
            time.sleep(3)
        report.update(remote_documents=names, old_removed=original.name not in names)
        report['unchanged_result'] = sync_one(state, provider, 'synthetic-update', text2, path)
        report['corpus_snapshot_after'] = corpus_snapshot()
        checks = [result == 'updated', row[0] == digest(text2), row[1] != original.name,
                  row[4] is None, str(new.state).split('.')[-1] == 'STATE_ACTIVE',
                  original.name not in names, names == [row[1]],
                  report['unchanged_result'] == 'skipped', before == report['corpus_snapshot_after']]
        report['status'] = 'PASS' if all(checks) else 'FAIL'
    except Exception as exc:
        report['error'] = safe_error(exc)
    finally:
        state.db.close()
        EVIDENCE.parent.mkdir(exist_ok=True)
        EVIDENCE.write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report, indent=2))
    if report['status'] != 'PASS':
        raise SystemExit(1)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps(safe_error(exc)))
        raise SystemExit(1)

"""Create a consistent local SQLite snapshot for migration. No network or key access."""
import json
from pathlib import Path
import sqlite3
import hashlib
from main import validate_existing_state

STORE = 'fileSearchStores/supportcorpus-ohechzol9lfz'
source = Path('data/sync.sqlite3')
target = Path('data/migration/sync.sqlite3')
if Path('data/run.lock').exists():
    raise SystemExit('Stop local sync before taking migration snapshot')
if target.exists():
    raise SystemExit('Snapshot exists: preserve it; do not overwrite automatically')
validate_existing_state(source, STORE)
target.parent.mkdir(parents=True, exist_ok=True)
reader = sqlite3.connect(f'file:{source.resolve().as_posix()}?mode=ro', uri=True)
writer = sqlite3.connect(target)
try:
    reader.backup(writer)
finally:
    writer.close()
    reader.close()
count = validate_existing_state(target, STORE)
manifest = dict(store=STORE, committed_documents=count,
                sha256=hashlib.sha256(target.read_bytes()).hexdigest(), bytes=target.stat().st_size)
target.with_suffix('.manifest.json').write_text(json.dumps(manifest, indent=2), encoding='utf-8')
print(json.dumps(manifest, indent=2))

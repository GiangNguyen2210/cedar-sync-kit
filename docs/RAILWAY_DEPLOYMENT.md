> **Superseded:** Railway Trial expired. The active deployment uses [GitHub Actions](GITHUB_ACTIONS_DEPLOYMENT.md). This runbook is retained for history; do not deploy it.

# Railway deployment runbook — PREPARATION ONLY

Do not create resources, deploy, push code, add a card, or upgrade until the user confirms active Trial and authorizes deployment. Budget is $0 out of pocket; usage must stay within Trial credits. Free plan has no cron. Trial expiry ends this solution's scheduling eligibility; disclose expiry in submission. Record plan, remaining credits, expiry, and any account/network restrictions before proceeding. Do not select Hobby as a workaround.

## Prepared safety controls

Set SYNC_ENABLED=false before the first deployment; the process exits 0 without source/provider requests. No cron initially. Set REQUIRE_EXISTING_STATE=true for all cloud runs: missing/empty/mismatched/pending state fails before source/provider requests. Keep this guard enabled. Never deploy with defaults alone.

## Configuration (dashboard, no deprecated railway.toml)

After approval only: one service built from Dockerfile, one replica, no public domain, no healthcheck, restart policy Never. Existing ENTRYPOINT runs python main.py; do not append main.py to it. Attach one volume at /data. Do not perform state migration in a pre-deploy command; migration needs the runtime volume.

Service variables:

- DATA_DIR=/data
- GEMINI_STORE_NAME=fileSearchStores/supportcorpus-ohechzol9lfz
- GEMINI_API_KEY: enter through Railway service variable UI, sealed if supported. Never in repository/build args/command text/screenshots.
- CONFIRMED_FREE_TIER=true (Gemini project remains Free Tier)
- REQUIRE_EXISTING_STATE=true
- SYNC_ENABLED=false during migration; true only after verification
- ARTICLE_LIMIT=30

## SQLite transfer

Stop local sync and keep it stopped while Railway owns sync. No overlapping writers across local/cloud: local locks do not protect separate filesystems.

Prepared local snapshot: data/migration/sync.sqlite3 and sync.manifest.json. Created using sqlite3 backup API, not a raw copy of an open database. Source DB preserved. If local sync changes afterward, create a fresh snapshot under a new path; do not transfer an outdated snapshot.

After approval and selecting the exact linked project/environment/service/volume:

1. Inspect volume root with `railway volume files list /`. Refuse to overwrite any existing sync.sqlite3; inspect/backup it first.
2. Upload snapshot to volume root (CLI paths are volume-relative):
   `railway volume files upload ./data/migration/sync.sqlite3 /sync.sqlite3`
3. Download it back to a separate local file:
   `railway volume files download /sync.sqlite3 ./data/migration/roundtrip.sqlite3`
4. Compare SHA-256 to local snapshot with Get-FileHash. Run read-only validation:
   `.\.venv\Scripts\python.exe -c "from pathlib import Path; from main import validate_existing_state; print(validate_existing_state(Path('data/migration/roundtrip.sqlite3'), 'fileSearchStores/supportcorpus-ohechzol9lfz'))"`
   Expected 30; integrity OK, correct store/document mappings, no pending operations. Do not print keys.
5. Confirm volume mount is /data; remote /data/sync.sqlite3 corresponds to uploaded /sync.sqlite3. No SQLite WAL or SHM sidecars needed for the backup snapshot. Do not migrate run.lock.

Keep snapshot private; it is operational state, not a public artifact. Never copy the synthetic update-verification database.

## Execution and evidence

After migration validation, enable SYNC_ENABLED=true and apply configuration with cron still absent. Applying configuration may itself launch a run; capture that separately from a manual trigger. Inspect its summary before proceeding. A stable corpus should yield added=0, updated=0, skipped=30; source changes may legitimately produce deltas, so investigate rather than force counters.

Enable daily cron `0 0 * * *` UTC = 07:00 Asia/Bangkok. Confirm Never restart and no active previous run. Trigger one explicit manual cron execution (dashboard or `railway cron run` after checking installed CLI help). Record execution ID, trigger type, timestamps, exit status, logs, store, counters, and duration.

Wait for a real scheduled execution. A manual trigger is not scheduled-run evidence. Compare state across executions by downloading a snapshot when no job is active and checking committed mappings/hash/pending fields; preserve logs before retention expiry. If deadline prevents waiting, report scheduled execution as pending, not PASS. Do not leave a temporary rapid schedule enabled.

For submission: export sanitized manual and scheduled logs plus /last-run.json into evidence/railway/. Add stable repository links after publication is authorized. Include configuration screenshot showing schedule and volume mount, Trial expiry, execution IDs and trigger types. Dashboard URLs may require login; provide committed artifacts for reviewers. No fabricated URL until a repository exists. A last-run artifact alone does not prove daily scheduling.

Rollback: set SYNC_ENABLED=false and disable schedule. Preserve volume and failed-run evidence. Never restore an old SQLite snapshot if remote documents changed; reconcile provider mappings first or restoring stale state can create duplicates. Do not delete volume or corpus store.

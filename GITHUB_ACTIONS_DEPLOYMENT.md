# GitHub Actions deployment — prepared, not published

## Eligibility / $0 gate

Use a standard ubuntu-latest hosted runner. Before publishing/enabling, inspect Actions availability, remaining included compute/storage for the actual account and repository visibility, and billing controls that block paid overage. A private repo can consume included quota; do not assume unlimited free usage. Do not enable paid usage. Keep SYNC_ENABLED repository variable absent/false until all gates pass. The private repository has been published and its manual execution verified.

## Durable state architecture

The same repository has a dedicated `sync-state` branch containing ONLY authenticated-encrypted `sync.sqlite3.enc` (and transient IN_FLIGHT marker). It is the source of truth, not Actions cache/artifacts. Encryption uses the established cryptography Fernet implementation with SYNC_STATE_KEY supplied from GitHub Secrets. Preserve a secure offline copy of this key: losing it makes the checkpoint unreadable. Do not commit plaintext state, keys, runtime directories, or SQLite snapshots, including in Git history. Encrypted history persists; restrict repository access where possible.

The default-branch workflow checks out code and state separately, decrypts to an ephemeral runtime directory, validates at least 30 committed mappings to the exact corpus store, builds the existing Dockerfile, persists an IN_FLIGHT lease, then runs Docker with that state. No empty-state fallback. Daily schedule is 12:21 UTC / 19:21 ICT; manual workflow_dispatch uses the default branch. Scheduled execution can be delayed/dropped by GitHub, and public inactive repositories can have schedules disabled. This is best-effort daily scheduling, not an exact-time SLA.

## Bootstrap AFTER repository/push approval

1. Stop local/cloud sync: GitHub concurrency cannot serialize an external local writer. Keep existing corpus and data/sync.sqlite3 unchanged.
2. Take a fresh validated backup with `python -m scripts.export_state` (existing snapshot is refused, never overwritten). If the existing snapshot is stale, adapt its destination to a new backup path before generating a fresh one. Validate integrity, store mapping, committed count and no pending operations.
3. Generate a Fernet key locally using `Fernet.generate_key()`. Save it in a password manager and GitHub Secret SYNC_STATE_KEY. Do not paste into chat or shell command text. Enter it in the local environment using a hidden Read-Host prompt, like the API key.
4. Encrypt from the workspace root:
   `.\.venv\Scripts\python.exe -m scripts.state_cipher encrypt data/migration/sync.sqlite3 .sync-state/sync.sqlite3.enc`
   Decrypt into a separate temporary path and run `python -m scripts.state_cipher validate PATH` before upload. No overwrite is allowed.
5. After approval, create/push a dedicated sync-state branch with only sync.sqlite3.enc. Never add the data/ directory. Default branch contains code and .github/workflows/daily-sync.yml. Do not merge the state branch into source. Branch must allow workflow token commits; enable read/write workflow permissions only for this reviewed repository.
6. GitHub repository Actions Secrets: GEMINI_API_KEY (same Free Tier project) and SYNC_STATE_KEY. Do not set secrets as repository variables. The store name is fixed in workflow to fileSearchStores/supportcorpus-ohechzol9lfz. Keep Gemini billing disabled.
7. Inspect uploaded branch contents/history and confirm encrypted state is present. Enable repository variable SYNC_ENABLED=true only after account $0 eligibility and bootstrap checks pass. Workflow does not trigger on push/PR.

## Verification

Run workflow_dispatch once. Expected unchanged corpus: added=0, updated=0, skipped=30, failed=0, container exit 0. Legitimate source changes may produce deltas; investigate rather than forcing expected counts. Confirm lease commit precedes Docker sync and final checkpoint commit removes it; state branch must have no IN_FLIGHT after a completed persisted run. Download encrypted checkpoint privately, decrypt locally and validate; this confirms persistence across runner lifetimes.

Wait for a genuine schedule-triggered run. Preserve run ID/URL, trigger type, timestamps, final workflow conclusion, Docker counters, and checkpoint commit SHA. Manual execution is not proof of a scheduled execution. Source repo must be default branch for schedule/dispatch availability.

The sync-evidence artifact contains only an allowlisted last-run summary and execution URL/type; retention is 14 days and is not durable state. GitHub logs show actual Docker results. For reviewers without private repo access, export sanitized logs/summary to evidence/github-actions/ and link them in the approved submission repository or share a separate submission artifact. Public access is not assumed. Do not invent links before publication.

## Failure / interruption recovery

- Normal sync failure: checkpoint pending state is encrypted and pushed despite failed sync step; job stays failed. Next run refuses pending migration state, requiring reconciliation. Do not clear pending just to retry.
- Crash/cancellation/timeout before checkpoint or Git push failure: durable IN_FLIGHT remains (or remote push outcome is uncertain). Next run refuses to start. Disable SYNC_ENABLED. Do not remove marker or rerun blindly.
- Confirm no old execution/container remains active. Inspect remote store documents and compare mappings/hashes with latest committed checkpoint; preserve available runner evidence. An upload that succeeded without a durable mapping requires explicit reconciliation. Do not repeat upload to discover the result.
- Only after remote reconciliation and a validated encrypted checkpoint are committed together may IN_FLIGHT be removed and scheduling re-enabled. Never roll back to stale state without reconciling remote documents.
- Do not use Actions 'rerun all jobs' to bypass safety. Workflow has a single concurrency group and cancel-in-progress=false, but lost-runner atomicity is handled by the durable lease, not by concurrency alone.

No Railway resources/billing are required. Railway preparation is superseded. Rebuild Docker for current guards before first hosted execution. Manual cloud execution verified: https://github.com/GiangNguyen2210/cedar-sync-kit/actions/runs/50477452721. Native scheduled execution verified: https://github.com/GiangNguyen2210/cedar-sync-kit/actions/runs/50515308981. Trigger: schedule; 30 skipped, 0 failed. Execution was delayed by approximately 4 hours 48 minutes.

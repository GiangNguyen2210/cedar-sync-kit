# Implementation evidence status

- Product warm-up: completed by user.
- Gemini Python PoC: one Markdown document indexed; marker and grounding verified.
- AI Studio Build PoC: user screenshots show same store, matching marker, URL and grounding supports.
- PoC query budget: exhausted (one Python request + one Build request). Python state tracks only its own request; do not run another probe query.
- PoC store: retained; cleanup not authorized yet.
- Production corpus upload: 30 documents uploaded, reported by user; store fileSearchStores/supportcorpus-ohechzol9lfz.
- Production YouTube answer screenshot: PENDING.
- Cloud resources / daily schedule / scheduled-run evidence: NOT CREATED.
- Billing: user screenshot shows Free Tier project; no separate invoice evidence.
- Provider-indexed chunk total: unavailable in inspected responses; limitation accepted by user.
- Implementation verification: 8 unittest tests passed after upload-config/logging/reconciliation fix; original scenarios (Markdown structure/relative links/code, newline hashing, initial/unchanged/updated sync, upload failure, cleanup recovery).
- Live scrape-only run: 30 Markdown files, 0 empty, 0 missing Article URL; includes 360051014713 (How to Use YouTube with OptiSigns). Corpus subsequently uploaded by user.
- Docker runtime verification blocked: Docker Desktop Linux engine pipe unavailable, including after attempting to start Desktop. Dockerfile is not yet build/run verified.

- Live unchanged sync: verified local data/last-run.json: success, added=0, updated=0, skipped=30, failed=0, duration=3.31 seconds.
- Assistant verification: in progress; existing AI Studio Build app will query corpus store, not synthetic PoC store. This is explicitly a Build workaround, not native Playground integration.
- Updated-article live sync: not yet verified (mock test only).

- Assistant Verification PASS for accepted AI Studio Build workaround: user-provided original screenshots saved in evidence/. Exact required question shown; answer has five bullets and one Article URL for 360051014713; retrieved context shows 360051014713.md from corpus store. UI reports three retrieved contexts, not total indexed chunks. No native Playground verification claimed.

- Docker verification: image support-sync:verify built successfully; isolated scrape-only container fetched 30 articles, status success, exit 0, 3.72 seconds. No API key passed. Failure-path output saved separately.
- Updated article live verification: BLOCKED in Codex because GEMINI_API_KEY is absent. Script poc/verify_updated_sync.py prepared to reuse original PoC fixture in the original PoC store with separate SQLite data/update-verification/sync.sqlite3. Not executed live yet.
- Regression tests: 8 passed in this phase. Corpus database was opened read-only for inspection only; no live corpus sync run.
- Updated live sync evidence read and verified: updated, STATE_ACTIVE, old_removed=true, new committed hash matches expected, subsequent skipped; corpus logical snapshots before/after identical.
- Railway preparation: runbook [docs/RAILWAY_DEPLOYMENT.md](../docs/RAILWAY_DEPLOYMENT.md); SQLite backup snapshot validated with 30 committed mappings and no pending state. No Railway resources created.
- Added SYNC_ENABLED and REQUIRE_EXISTING_STATE safety guards; 10 regression tests pass. Docker image must be rebuilt for these new guards before cloud deployment.
- Railway eligibility pending user confirmation: Free has no cron, Trial supports cron. No paid billing authorized.

- Railway Trial expired per user; no upgrade. Deployment candidate switched to GitHub Actions. Workflow + encrypted durable state + fail-closed lease prepared; 11 regression tests pass. No repository publication, secrets configuration or hosted execution performed.

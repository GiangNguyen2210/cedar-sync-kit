# Support document sync

One-shot Python job: Zendesk → Markdown → Gemini File Search, with SQLite state. Requires Python 3.12+, a Gemini **Free Tier project with billing disabled**, and an existing dedicated corpus store. The PoC store is retained separately; no store is created automatically.

## Setup and local run

```powershell
python -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
# Enter GEMINI_API_KEY securely in this terminal; never commit it.
$env:GEMINI_STORE_NAME = 'fileSearchStores/YOUR_CORPUS_STORE'
$env:CONFIRMED_FREE_TIER = 'true'
.\.venv\Scripts\python.exe main.py --scrape-only
.\.venv\Scripts\python.exe -m unittest -v
# Live upload only after account/store authorization:
.\.venv\Scripts\python.exe main.py
```

See `.env.sample` for configuration (not loaded automatically). The corpus contains at least 30 latest-updated articles including YouTube article `360051014713`. Every run also revisits all previously tracked IDs. Relative links, headings and fenced code remain in Markdown; source URLs are included. Source deletions fail visibly; automatic removal is outside this version.

## Chunking and consistency

Managed whitespace chunking: max 400 whitespace-delimited words, overlap 50 (not model tokenizer tokens), balancing article context against duplication. Each article is one Markdown document. `embedded_files` counts successful new/replacement indexing in this run. `embedded_chunks` is `null`: a provider-indexed total was not exposed in verified responses; retrieved contexts are not a substitute. This accepted limitation remains a rubric risk.

SQLite persists committed hashes, document mappings and pending replacements. Updates index first, remove the old document, then commit. Chat should not run during replacement: this is not an atomic retrieval switch. An ambiguous upload stops rather than duplicating. Preserve `data/sync.sqlite3`; inspect remote documents and reconcile the pending row before retrying. Never reset state to retry. A stale `run.lock` requires confirming no run is active before removal.

## Docker and daily job

```text
docker build -t support-sync .
docker run --rm --env-file .env -v support-data:/data support-sync
```

GitHub Actions candidate: daily `17 0 * * *` UTC plus manual dispatch; Docker runs with decrypted SQLite from an encrypted durable `sync-state` branch. No cache fallback. A durable in-flight lease blocks unsafe recovery after interrupted runs. Setup, secrets, migration, $0 eligibility and recovery: [deployment runbook](GITHUB_ACTIONS_DEPLOYMENT.md). Workflow is prepared, **not yet published or cloud-verified**. Job logs URL: **pending approval/deployment**.

Assistant screenshot: [YouTube answer](evidence/assistant-answer.png), [question/config](evidence/assistant-question.png), [retrieved source](evidence/assistant-sources.png). Verified from user-provided screenshots. AI Studio Build will use the same corpus store and exact required prompt; native Playground equivalence and unavailable indexed-chunk count are accepted limitations. Existing synthetic PoC is not submission evidence for YouTube. Mock tests do not establish live upload or cloud success.

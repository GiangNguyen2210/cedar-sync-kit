# Support Document Sync

Python → Zendesk → Markdown → Gemini File Search, with incremental SQLite state.

## Setup and run

Requires Python 3.10+ (Docker: 3.12), a Gemini Free Tier project, and `GEMINI_API_KEY` set securely in your environment. For a fresh setup use a dedicated empty store; for an existing store restore its matching SQLite checkpoint first. `.env.sample` lists variables; `.env` is not loaded automatically.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
$env:GEMINI_STORE_NAME = "fileSearchStores/YOUR_STORE"
$env:CONFIRMED_FREE_TIER = "true"
& $py main.py
& $py -m unittest discover -s tests -v
```

Preserve `data/sync.sqlite3`; never run an existing populated store with empty state. To inspect ingestion without uploading: `& $py main.py --scrape-only`. Docker: `docker build -t support-sync .`, then run with the same environment and persistent data mounted at `/data` (see [deployment guide](docs/GITHUB_ACTIONS_DEPLOYMENT.md)).

## Sync and daily job

At least 30 articles include the YouTube guide. SHA-256 detects changes; SQLite tracks committed mappings and pending updates. Managed whitespace chunking uses **400 words with 50-word overlap**. Logs report indexed files; `embedded_chunks=null` because total provider-indexed chunks are unavailable through the verified interface. Retrieved contexts are not that total.

[Verified scheduled Docker execution and logs](https://github.com/GiangNguyen2210/cedar-sync-kit/actions/runs/50515308981) · [Saved execution evidence](evidence/github-actions/scheduled-50515308981). Daily cron: **12:21 UTC / 19:21 ICT**; GitHub may delay scheduling. Encrypted SQLite checkpoints persist on `sync-state`, with a fail-closed in-flight lease. Repository logs require access while private. [Setup/recovery](docs/GITHUB_ACTIONS_DEPLOYMENT.md); [Railway approach (superseded)](docs/RAILWAY_DEPLOYMENT.md).

Verified: [30 indexed documents](evidence/local/corpus-upload-evidence.json), [unchanged run: 30 skipped](evidence/local/unchanged-sync-evidence.json), [updated-document replacement](evidence/updated-sync.json), and 11 regression tests.

## Assistant screenshot

![Assistant answering how to add a YouTube video, with its source URL](evidence/assistant-answer.png)

Verified in **AI Studio Build**, using the required system prompt and API-uploaded corpus; **not native Playground integration**. [Question/configuration](evidence/assistant-question.png) · [Retrieved sources](evidence/assistant-sources.png).

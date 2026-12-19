# Support Document Sync

Python pipeline that collects OptiSigns support articles through Zendesk, converts them to Markdown, and incrementally synchronizes them with Gemini File Search.

## Setup and local run

Python 3.10+ (Docker uses Python 3.12) and a Gemini Free Tier project with billing disabled. Set `GEMINI_API_KEY` securely in your environment, then use a dedicated empty corpus store for a fresh setup.

```powershell
python -m venv .venv
$py = ".\.venv\Scripts\python.exe"
& $py -m pip install -r requirements.txt
$env:GEMINI_STORE_NAME = "fileSearchStores/YOUR_STORE"
$env:CONFIRMED_FREE_TIER = "true"
& $py main.py
& $py -m unittest -v
```

See `.env.sample` for configuration (not loaded automatically). Preserve `data/sync.sqlite3`; never pair an existing populated store with empty state.

## Docker

```powershell
docker build -t support-sync .
docker run --rm -e GEMINI_API_KEY -e GEMINI_STORE_NAME -e CONFIRMED_FREE_TIER -e DATA_DIR=/data --mount "type=bind,source=$($PWD.Path)\data,target=/data" support-sync
```

## Synchronization and retrieval

The corpus contains at least 30 articles, including the required YouTube guide. SHA-256 hashes identify new, updated and unchanged content. SQLite tracks document mappings and pending updates. Gemini handles whitespace chunking (400 words, overlap 50), embedding and retrieval.

Successful indexing is logged as `embedded_files`. Total provider-indexed chunks are unavailable through the verified interface; `embedded_chunks` is therefore null.

## Deployment and verified results

GitHub Actions is configured to run the Docker job daily at 12:21 UTC (19:21 ICT), using encrypted durable SQLite checkpoints.

- [Successful hosted execution](https://github.com/GiangNguyen2210/cedar-sync-kit/actions/runs/50477452721)
- [Successful automatic execution](https://github.com/GiangNguyen2210/cedar-sync-kit/actions/runs/50515308981) | [Evidence](evidence/github-actions/scheduled-50515308981). GitHub scheduling may be delayed.
- [Deployment and recovery guide](GITHUB_ACTIONS_DEPLOYMENT.md)
- [30 documents indexed](evidence/local); [unchanged run skipped 30](evidence/local/unchanged-sync-evidence.json); [updated-document verification](evidence/updated-sync.json); 11 tests passed.

## Assistant verification

[YouTube answer](evidence/assistant-answer.png) | [Configuration](evidence/assistant-question.png) | [Retrieved sources](evidence/assistant-sources.png)

Verified using AI Studio Build with the required system instruction and the existing corpus store. Native Playground integration was unavailable.

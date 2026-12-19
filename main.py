"""One-shot Zendesk -> Markdown -> Gemini sync. See README before live execution."""
import argparse
import hashlib
import json
import os
import re
from pathlib import Path
import sqlite3
import time
from datetime import datetime, timezone

BASE = 'https://support.optisigns.com'
YOUTUBE = '360051014713'


# Format an error while redacting credentials.
def safe_error(exc):
    message = str(getattr(exc, 'message', None) or exc)
    for name, value in os.environ.items():
        if value and any(part in name.upper() for part in ('KEY', 'TOKEN', 'SECRET', 'PASSWORD')):
            message = message.replace(value, '<REDACTED>')
    message = re.sub(r'(?i)(key|api[_-]?key|x-goog-api-key|authorization|access_token)([\s\"\']*[:=][\s\"\']*)([^\s,;&\"\'}]+)', r'\1\2<REDACTED>', message)
    message = re.sub(r'(?i)Bearer\s+[^\s\"\']+', 'Bearer <REDACTED>', message)
    message = re.sub(r'AIza[\w-]+', '<REDACTED>', message)
    return {'error_type': type(exc).__name__, 'http_status': getattr(exc, 'code', None), 'message': message[:2000]}


# Configure Markdown uploads with bounded whitespace chunks.
def upload_config(name):
    return {'display_name': name, 'mime_type': 'text/markdown',
            'chunking_config': {'white_space_config': {'max_tokens_per_chunk': 400, 'max_overlap_tokens': 50}}}


# Convert an HTML article into clean Markdown.
def markdown(article):
    from bs4 import BeautifulSoup
    from markdownify import markdownify
    soup = BeautifulSoup(article['body'], 'html.parser')
    for node in soup.select('script,style,nav,aside,.advertisement'):
        node.decompose()
    body = markdownify(str(soup), heading_style='ATX').strip()
    return f"# {article['title']}\n\nArticle URL: {article['html_url']}\n\n{body}\n"


# Hash content with normalized line endings.
def digest(text):
    return hashlib.sha256(text.replace('\r\n', '\n').encode('utf-8')).hexdigest()


# Fetch the required YouTube article and a bounded Zendesk corpus.
def fetch(limit):
    import httpx
    articles = {}
    with httpx.Client(timeout=30, follow_redirects=True) as client:
        # Fetch a same-host page with bounded retries for transient errors.
        def get(url):
            if not url.startswith(BASE + '/'):
                raise ValueError('Unexpected pagination host')
            for attempt in range(4):
                response = client.get(url)
                if response.status_code == 429 or response.status_code >= 500:
                    if attempt == 3:
                        response.raise_for_status()
                    time.sleep(min(float(response.headers.get('Retry-After', 2 ** attempt)), 30))
                    continue
                response.raise_for_status()
                return response.json()
        article = get(f'{BASE}/api/v2/help_center/en-us/articles/{YOUTUBE}.json')['article']
        articles[str(article['id'])] = article
        url = f'{BASE}/api/v2/help_center/en-us/articles.json?per_page=100&sort_by=updated_at&sort_order=desc'
        while url and len(articles) < limit:
            page = get(url)
            for article in page['articles']:
                if article.get('body') and not article.get('draft'):
                    articles[str(article['id'])] = article
                if len(articles) >= limit:
                    break
            url = page.get('next_page')
    if len(articles) < limit:
        raise RuntimeError('Insufficient articles')
    return articles


class State:
    # Open the synchronization database and create its tables.
    def __init__(self, path):
        self.db = sqlite3.connect(path)
        self.db.execute('CREATE TABLE IF NOT EXISTS articles (id TEXT PRIMARY KEY, hash TEXT, document TEXT, pending_hash TEXT, pending_document TEXT, phase TEXT)')
        self.db.execute('CREATE TABLE IF NOT EXISTS settings (key TEXT PRIMARY KEY, value TEXT)')
        self.db.commit()

    # Read the committed and pending state for an article.
    def row(self, identity):
        return self.db.execute('SELECT hash,document,pending_hash,pending_document,phase FROM articles WHERE id=?', (identity,)).fetchone()

    # Persist an upload intent before contacting the provider.
    def pending(self, identity, value):
        self.db.execute("INSERT INTO articles(id,pending_hash,phase) VALUES (?,?,'uploading') ON CONFLICT(id) DO UPDATE SET pending_hash=excluded.pending_hash,phase='uploading'", (identity, value))
        self.db.commit()

    # Record the indexed replacement before removing the old document.
    def uploaded(self, identity, document):
        self.db.execute("UPDATE articles SET pending_document=?,phase='indexed' WHERE id=?", (document, identity))
        self.db.commit()

    # Commit the replacement hash and document mapping.
    def commit(self, identity):
        self.db.execute('UPDATE articles SET hash=pending_hash,document=pending_document,pending_hash=NULL,pending_document=NULL,phase=NULL WHERE id=?', (identity,))
        self.db.commit()


# Sync one article, refusing to repeat an upload with an unknown outcome.
def sync_one(state, provider, identity, text, path):
    value = digest(text)
    row = state.row(identity)
    if row and row[4] == 'uploading':
        raise RuntimeError('Ambiguous pending upload; reconcile remote documents before retry')
    if row and row[4] == 'indexed':
        if row[1]:
            provider.delete(row[1])
        state.commit(identity)
        row = state.row(identity)
    if row and row[0] == value:
        return 'skipped'
    old = row[1] if row else None
    state.pending(identity, value)
    document = provider.upload(path)
    state.uploaded(identity, document)
    if old:
        provider.delete(old)
    state.commit(identity)
    return 'updated' if old else 'added'


class Gemini:
    # Connect to an existing store without creating resources.
    def __init__(self, store):
        from google import genai
        from google.genai import types
        self.client = genai.Client(api_key=os.environ['GEMINI_API_KEY'], http_options=types.HttpOptions(timeout=60000, retry_options=types.HttpRetryOptions(attempts=1)))
        self.store = store
        self.client.file_search_stores.get(name=store)

    # Upload Markdown and confirm the indexed document is active.
    def upload(self, path):
        operation = self.client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=self.store, file=str(path),
            config=upload_config(path.name))
        deadline = time.monotonic() + 300
        while not operation.done:
            if time.monotonic() > deadline:
                raise TimeoutError('Index timeout')
            time.sleep(3)
            operation = self.client.operations.get(operation)
        if operation.error:
            raise RuntimeError('Index operation failed')
        name = operation.response.document_name
        document = self.client.file_search_stores.documents.get(name=name)
        if str(document.state).split('.')[-1] != 'STATE_ACTIVE':
            raise RuntimeError('Document not active')
        return name

    # Delete a document, tolerating an already absent resource.
    def delete(self, name):
        try:
            self.client.file_search_stores.documents.delete(name=name, config={'force': True})
        except Exception as exc:
            if getattr(exc, 'code', None) != 404:
                raise


# Reject missing, mismatched or pending state before migration.
def validate_existing_state(path, store, minimum=30):
    if not path.is_file():
        raise RuntimeError('Existing synchronization database required; refusing empty-state sync')
    connection = sqlite3.connect(path.resolve().as_uri() + '?mode=ro', uri=True)
    try:
        if connection.execute('PRAGMA integrity_check').fetchone()[0] != 'ok':
            raise RuntimeError('State integrity check failed')
        mapping = connection.execute("SELECT value FROM settings WHERE key='store'").fetchone()
        count = connection.execute("SELECT count(*) FROM articles WHERE hash IS NOT NULL AND document IS NOT NULL").fetchone()[0]
        if not mapping or mapping[0] != store or count < minimum:
            raise RuntimeError('State store mismatch or insufficient committed documents')
        if connection.execute('SELECT count(*) FROM articles WHERE phase IS NOT NULL').fetchone()[0]:
            raise RuntimeError('Pending operations require reconciliation before migration')
        names = connection.execute('SELECT document FROM articles WHERE document IS NOT NULL').fetchall()
        if any(not name.startswith(store + '/documents/') for (name,) in names):
            raise RuntimeError('Document mappings belong to a different store')
        return count
    finally:
        connection.close()


# Run one guarded sync or scrape-only job and write its summary.
def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--scrape-only', action='store_true')
    parser.add_argument('--only-article', help='Process one article from the fetched corpus for controlled verification')
    args = parser.parse_args()
    if os.getenv('SYNC_ENABLED', 'true') != 'true':
        print(json.dumps({'status': 'disabled', 'reason': 'SYNC_ENABLED is not true; no source or provider calls'}))
        return
    directory = Path(os.getenv('DATA_DIR', 'data'))
    if not args.scrape_only and os.getenv('REQUIRE_EXISTING_STATE') == 'true':
        validate_existing_state(directory / 'sync.sqlite3', os.environ['GEMINI_STORE_NAME'])
    directory.mkdir(parents=True, exist_ok=True)
    lock = directory / 'run.lock'
    try:
        descriptor = os.open(lock, os.O_CREAT | os.O_EXCL | os.O_WRONLY)
    except FileExistsError:
        raise RuntimeError('Run lock exists; check for active run before removing stale lock')
    os.close(descriptor)
    started = time.monotonic()
    state = None
    report = dict(timestamp=datetime.now(timezone.utc).isoformat(), added=0, updated=0, skipped=0,
                  embedded_files=0, embedded_chunks=None, chunk_count_reason='Provider total not exposed in verified interface', failed=0, status='failed')
    try:
        limit = int(os.getenv('ARTICLE_LIMIT', '30'))
        if limit < 30:
            raise ValueError('ARTICLE_LIMIT must be at least 30')
        articles = fetch(limit)
        state = State(directory / 'sync.sqlite3')
        provider = None
        if not args.scrape_only:
            if os.getenv('CONFIRMED_FREE_TIER') != 'true':
                raise RuntimeError('Confirm project Free Tier before live sync')
            store = os.environ['GEMINI_STORE_NAME']
            previous = state.db.execute("SELECT value FROM settings WHERE key='store'").fetchone()
            if previous and previous[0] != store:
                raise RuntimeError('Store changed: use separate state directory')
            state.db.execute("INSERT OR IGNORE INTO settings VALUES ('store',?)", (store,))
            state.db.commit()
            provider = Gemini(store)
        import httpx
        for (identity,) in state.db.execute('SELECT id FROM articles').fetchall():
            if identity not in articles:
                r = httpx.get(f'{BASE}/api/v2/help_center/en-us/articles/{identity}.json', timeout=30)
                r.raise_for_status()
                articles[identity] = r.json()['article']
        docs = directory / 'markdown'
        docs.mkdir(exist_ok=True)
        for identity, article in articles.items():
            if args.only_article and identity != args.only_article:
                continue
            text = markdown(article)
            path = docs / f'{identity}.md'
            path.write_text(text, encoding='utf-8')
            if provider:
                try:
                    result = sync_one(state, provider, identity, text, path)
                    report[result] += 1
                    report['embedded_files'] += int(result != 'skipped')
                except Exception as exc:
                    report['error'] = dict(article_id=identity, stage='sync', **safe_error(exc))
                    report['failed'] += 1
                    raise
        report.update(status='success', fetched_articles=len(articles), mode='scrape-only' if args.scrape_only else 'sync')
    finally:
        if state is not None:
            state.db.close()
        report['duration_seconds'] = round(time.monotonic() - started, 2)
        (directory / 'last-run.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
        print(json.dumps(report))
        lock.unlink()


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        print(json.dumps(dict(status='failed', **safe_error(exc))))
        raise SystemExit(1)

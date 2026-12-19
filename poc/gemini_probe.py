"""Isolated, bounded P02 probe. No billing changes; requires google-genai."""
import argparse
import json
import os
from pathlib import Path
import secrets
import sys
import time

ROOT = Path(__file__).resolve().parent
STATE = ROOT / 'probe-state.json'
EVIDENCE = ROOT / 'probe-evidence.json'


def save(path, value):
    temporary = path.with_suffix('.tmp')
    temporary.write_text(json.dumps(value, indent=2, ensure_ascii=False), encoding='utf-8')
    temporary.replace(path)


def main():
    parser = argparse.ArgumentParser(__doc__)
    parser.add_argument('action', choices=['prepare', 'query', 'inspect', 'cleanup'])
    parser.add_argument('--confirmed-free-tier', action='store_true')
    args = parser.parse_args()
    if not args.confirmed_free_tier:
        sys.exit('STOP: verify this key belongs to a Free Tier project with billing disabled; then pass --confirmed-free-tier.')
    key = os.environ.get('GEMINI_API_KEY')
    if not key:
        sys.exit('GEMINI_API_KEY absent. Run in the PowerShell session containing the key.')
    from google import genai
    from google.genai import types
    client = genai.Client(api_key=key, http_options=types.HttpOptions(
        timeout=60000, retry_options=types.HttpRetryOptions(attempts=1)))
    state = json.loads(STATE.read_text(encoding='utf-8')) if STATE.exists() else {}
    evidence = json.loads(EVIDENCE.read_text(encoding='utf-8')) if EVIDENCE.exists() else {}
    if args.action == 'prepare':
        if STATE.exists():
            sys.exit('STOP: probe already attempted; use inspect/query/cleanup. Do not recreate resources.')
        state = {'creation_attempted': True, 'queries_attempted': 0,
                 'upload_attempted': False, 'marker': secrets.token_hex(16)}
        save(STATE, state)  # Never retry ambiguous creates automatically.
        fixture = ROOT / 'fixture.md'
        fixture.write_text('# P02 synthetic fixture\n\nArticle URL: https://example.invalid/p02-fixture\n\n'
                           'The synthetic OptiSigns probe recovery code is ' + state['marker'] + '.\n', encoding='utf-8')
        store = client.file_search_stores.create(config={'display_name': 'p02-probe-' + state['marker'][:12]})
        state['store'] = store.name
        save(STATE, state)
        state['upload_attempted'] = True
        save(STATE, state)
        operation = client.file_search_stores.upload_to_file_search_store(
            file_search_store_name=store.name, file=str(fixture),
            config={'display_name': 'p02-fixture.md', 'mime_type': 'text/markdown'})
        state['operation'] = operation.name
        save(STATE, state)
        deadline = time.monotonic() + 180
        while not operation.done:
            if time.monotonic() >= deadline:
                sys.exit('Indexing timeout; resource retained. Use inspect, do not upload again.')
            time.sleep(3)
            operation = client.operations.get(operation)
        evidence['operation'] = operation.model_dump(mode='json', exclude_none=True)
        save(EVIDENCE, evidence)
        if operation.error:
            sys.exit('Indexing failed; see evidence. Resource retained for cleanup.')
        state['indexed'] = True
        save(STATE, state)
        print('Index operation completed. Run inspect before query. Store:', store.name)
    else:
        if not state.get('store') or state.get('cleaned'):
            sys.exit('No active recorded PoC store. Do not create another automatically.')
        store_name = state['store']
        if args.action == 'inspect':
            store = client.file_search_stores.get(name=store_name)
            documents = list(client.file_search_stores.documents.list(parent=store_name))
            evidence['store'] = store.model_dump(mode='json', exclude_none=True)
            evidence['documents'] = [d.model_dump(mode='json', exclude_none=True) for d in documents]
            evidence['metrics'] = {'provider_indexed_chunks': None,
                                   'reason': 'No verified public indexed-chunk counter',
                                   'listed_documents': len(documents),
                                   'application_generated_chunks': None}
            save(EVIDENCE, evidence)
            print('Store:', store_name, 'documents:', len(documents), 'See evidence for states.')
        elif args.action == 'query':
            if not state.get('indexed'):
                sys.exit('Indexing not confirmed completed.')
            if state['queries_attempted'] >= 2:
                sys.exit('Maximum two query attempts reached (including failed requests).')
            state['queries_attempted'] += 1
            save(STATE, state)
            # The answer marker is deliberately absent from this request.
            response = client.models.generate_content(
                model='gemini-3.5-flash-lite',
                contents='What is the synthetic OptiSigns probe recovery code? Cite the document and its Article URL.',
                config=types.GenerateContentConfig(
                    system_instruction='Only answer using File Search documents. If absent, say unknown. Be concise.',
                    tools=[types.Tool(file_search=types.FileSearch(file_search_store_names=[store_name]))],
                    max_output_tokens=512))
            payload = response.model_dump(mode='json', exclude_none=True)
            text = response.text or ''
            evidence.setdefault('queries', []).append({'response': payload,
                'marker_matches': state['marker'] in text,
                'url_matches': 'https://example.invalid/p02-fixture' in text})
            save(EVIDENCE, evidence)
            print(text)
            print('Marker matches:', state['marker'] in text,
                  'Grounding must be checked separately in probe-evidence.json.')
        elif args.action == 'cleanup':
            if not store_name.startswith('fileSearchStores/'):
                sys.exit('Invalid stored resource name; refusing cleanup.')
            client.file_search_stores.delete(name=store_name, config={'force': True})
            state['cleaned'] = True
            save(STATE, state)
            print('Deleted only recorded PoC store and its documents:', store_name)


if __name__ == '__main__':
    try:
        main()
    except Exception as exc:
        # Do not print exception text/URLs: they might contain credentials.
        print('STOP:', type(exc).__name__, 'status:', getattr(exc, 'code', 'unknown'),
              'No automatic retry. Resources, if any, retained; inspect state.', file=sys.stderr)
        sys.exit(1)

import tempfile
import unittest
from pathlib import Path
from main import State, digest, markdown, sync_one


class FakeProvider:
    # Initialize the fake provider counters and failure flag.
    def __init__(self):
        self.uploads = 0
        self.deleted = []
        self.fail = False

    # Simulate an upload or a configured timeout.
    def upload(self, path):
        self.uploads += 1
        if self.fail:
            raise TimeoutError()
        return 'documents/' + str(self.uploads)

    # Record a simulated document deletion.
    def delete(self, name):
        self.deleted.append(name)


class SyncTests(unittest.TestCase):
    # Verify initial, unchanged and replacement synchronization.
    def test_initial_unchanged_updated(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(Path(directory) / 'state.db')
            provider = FakeProvider()
            self.assertEqual(sync_one(state, provider, '1', 'first', Path('1.md')), 'added')
            self.assertEqual(sync_one(state, provider, '1', 'first', Path('1.md')), 'skipped')
            self.assertEqual(sync_one(state, provider, '1', 'second', Path('1.md')), 'updated')
            self.assertEqual(provider.uploads, 2)
            self.assertEqual(provider.deleted, ['documents/1'])
            self.assertEqual(state.row('1')[0], digest('second'))
            state.db.close()

    # Verify an ambiguous upload is neither committed nor repeated.
    def test_failed_upload_not_committed_or_retried(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(Path(directory) / 'state.db')
            provider = FakeProvider()
            provider.fail = True
            with self.assertRaises(TimeoutError):
                sync_one(state, provider, '1', 'body', Path('1.md'))
            self.assertIsNone(state.row('1')[0])
            with self.assertRaises(RuntimeError):
                sync_one(state, provider, '1', 'body', Path('1.md'))
            self.assertEqual(provider.uploads, 1)
            state.db.close()

    # Verify deletion recovery reuses the indexed replacement.
    def test_cleanup_failure_resumes_without_reupload(self):
        with tempfile.TemporaryDirectory() as directory:
            state = State(Path(directory) / 'state.db')
            provider = FakeProvider()
            sync_one(state, provider, '1', 'first', Path('1.md'))
            original = provider.delete
            # Simulate a document deletion timeout.
            def failure(name):
                raise TimeoutError()
            provider.delete = failure
            with self.assertRaises(TimeoutError):
                sync_one(state, provider, '1', 'second', Path('1.md'))
            self.assertEqual(state.row('1')[0], digest('first'))
            provider.delete = original
            self.assertEqual(sync_one(state, provider, '1', 'second', Path('1.md')), 'skipped')
            self.assertEqual(provider.uploads, 2)
            state.db.close()

    # Verify headings, code, relative links and source URLs survive conversion.
    def test_markdown_structure(self):
        result = markdown({'title': 'Title', 'html_url': 'https://example.org/a',
            'body': '<nav>REMOVE</nav><h2>Steps</h2><a href="../other">Next</a><pre><code>print(1)\nprint(2)</code></pre>'})
        self.assertIn('## Steps', result)
        self.assertIn('(../other)', result)
        self.assertIn('```', result)
        self.assertIn('print(1)\nprint(2)', result)
        self.assertNotIn('REMOVE', result)
        self.assertIn('Article URL: https://example.org/a', result)

    # Verify newline normalization and content-sensitive hashes.
    def test_hash_normalizes_newlines(self):
        self.assertEqual(digest('a\r\nb'), digest('a\nb'))
        self.assertNotEqual(digest('a'), digest('b'))


if __name__ == '__main__':
    unittest.main()

class MigrationGuardTests(unittest.TestCase):
    # Verify missing state is rejected without creating a database.
    def test_missing_state_refused_without_creating_database(self):
        from main import validate_existing_state
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'missing.db'
            with self.assertRaises(RuntimeError):
                validate_existing_state(path, 'fileSearchStores/corpus')
            self.assertFalse(path.exists())

    # Verify mismatched stores and pending operations block migration.
    def test_wrong_store_or_pending_refused(self):
        from main import validate_existing_state
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / 'state.db'
            state = State(path)
            store = 'fileSearchStores/corpus'
            state.db.execute("INSERT INTO settings VALUES ('store',?)", (store,))
            state.pending('one', 'hash')
            state.uploaded('one', store + '/documents/one')
            state.commit('one')
            self.assertEqual(validate_existing_state(path, store, 1), 1)
            with self.assertRaises(RuntimeError):
                validate_existing_state(path, 'fileSearchStores/wrong', 1)
            state.pending('one', 'new-hash')
            with self.assertRaises(RuntimeError):
                validate_existing_state(path, store, 1)
            state.db.close()

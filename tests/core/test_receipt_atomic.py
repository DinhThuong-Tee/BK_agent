"""Receipt claims must be atomic across independent SQLite connections."""
from concurrent.futures import ThreadPoolExecutor
from threading import Barrier
from unittest.mock import patch

from app import chat_store


def test_parallel_claims_have_exactly_one_owner(tmp_path):
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''):
        with chat_store.connection():
            pass
        barrier = Barrier(12)

        def claim(_):
            barrier.wait(timeout=10)
            return chat_store.claim_receipt('session', 'request', 'same-fingerprint')

        with ThreadPoolExecutor(max_workers=12) as pool:
            results = list(pool.map(claim, range(12)))
        assert sum(owned for owned, _ in results) == 1
        assert all(row == ('same-fingerprint', None) for _, row in results)


def test_claim_never_replaces_original_fingerprint(tmp_path):
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value=''):
        assert chat_store.claim_receipt('session', 'request', 'first') == (True, ('first', None))
        assert chat_store.claim_receipt('session', 'request', 'different') == (False, ('first', None))


def test_postgres_claim_delegates_without_opening_sqlite(tmp_path):
    with patch.object(chat_store, 'DB_PATH', tmp_path / 'chat.db'), \
         patch.object(chat_store, 'postgres_url', return_value='fake-dsn'), \
         patch('app.chat_postgres.claim_receipt', create=True, return_value=(True, ('fp', None))) as claim:
        assert chat_store.claim_receipt('s', 'r', 'fp') == (True, ('fp', None))
        claim.assert_called_once_with('fake-dsn', 's', 'r', 'fp')
        assert not chat_store.DB_PATH.exists()

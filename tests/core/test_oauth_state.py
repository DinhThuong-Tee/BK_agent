"""app.core.oauth.state.PendingStates replaces the two hand-written OAuth state stores (Phase 3)."""
import pytest
from fastapi import HTTPException

from app.core.oauth.state import PendingStates


def test_a_state_is_taken_once_with_its_payload():
    store = PendingStates(ttl=600, limit=20)
    store.add("s1", "verifier", now=100)
    assert store.take("s1", now=200) == ("verifier",)
    assert store.take("s1", now=200) is None


def test_expired_states_are_refused_and_pruned():
    store = PendingStates(ttl=600, limit=20)
    store.add("old", "gmail", "v", now=0)
    assert store.take("old", now=601) is None
    store.add("old2", "v", now=0)
    assert store.prune(now=600) == ["old2"]
    assert "old2" not in store


def test_too_many_open_flows_is_429_until_some_expire():
    store = PendingStates(ttl=600, limit=2)
    store.add("a", "v", now=0)
    store.add("b", "v", now=10)
    with pytest.raises(HTTPException) as refused:
        store.add("c", "v", now=20)
    assert refused.value.status_code == 429
    store.add("c", "v", now=601)  # "a" expired
    assert set(store) == {"b", "c"}

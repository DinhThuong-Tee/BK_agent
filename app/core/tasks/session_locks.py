"""One lock per chat session: a turn holds its session's lock while it reads and writes the task state, so two turns
of one chat run one after the other and other chats are not held up."""
from __future__ import annotations

import threading
from contextlib import contextmanager

# One lock per chat session. The global lock this replaces was held across model calls, Google requests,
# Playwright and the 90-second agent loop, so one slow task blocked every other chat (Phase 4e).
# Entries are [lock, users] and leave the table when the last user is done, as in session_guard (review F061).
_session_locks: dict[str, list] = {}
_session_locks_guard = threading.Lock()


@contextmanager
def session_lock(session: str):
    with _session_locks_guard:
        entry = _session_locks.setdefault(session, [threading.RLock(), 0])
        entry[1] += 1
    try:
        with entry[0]:
            yield
    finally:
        with _session_locks_guard:
            entry[1] -= 1
            if entry[1] == 0:
                del _session_locks[session]

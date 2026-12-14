"""Non-blocking per-session guard across threads and local app processes."""
from __future__ import annotations

import errno
import hashlib
import os
import tempfile
import threading
from contextlib import contextmanager
from pathlib import Path

_guard = threading.Lock()
_locks = {}


@contextmanager
def session_guard(session_id: str):
    """Yield False when another local request already owns this session."""
    key = hashlib.sha256(session_id.encode('utf-8')).hexdigest()
    with _guard:
        entry = _locks.setdefault(key, [threading.Lock(), 0])
        entry[1] += 1
    acquired = entry[0].acquire(blocking=False)
    try:
        if not acquired:
            yield False
            return
        path = Path(tempfile.gettempdir()) / ('bk-copilot-session-' + key + '.lock')
        with path.open('a+b') as handle:
            if os.fstat(handle.fileno()).st_size == 0:
                handle.write(b'0')
                handle.flush()
            handle.seek(0)
            try:
                if os.name == 'nt':
                    import msvcrt
                    msvcrt.locking(handle.fileno(), msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl
                    fcntl.flock(handle.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
            except OSError as exc:
                if exc.errno not in {errno.EACCES, errno.EAGAIN, errno.EDEADLK}:
                    raise
                yield False
                return
            try:
                yield True
            finally:
                if os.name == 'nt':
                    handle.seek(0)
                    msvcrt.locking(handle.fileno(), msvcrt.LK_UNLCK, 1)
                else:
                    fcntl.flock(handle.fileno(), fcntl.LOCK_UN)
    finally:
        if acquired:
            entry[0].release()
        with _guard:
            entry[1] -= 1
            if entry[1] == 0:
                del _locks[key]

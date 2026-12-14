"""Session serialization uses only temporary lock files, including across processes."""
import os
import subprocess
import sys
from uuid import uuid4

import pytest

from app.core import session_guard as guard


def test_guard_serializes_only_matching_session(tmp_path, monkeypatch):
    monkeypatch.setattr(guard.tempfile, 'gettempdir', lambda: str(tmp_path))
    with guard.session_guard('one') as first:
        assert first
        with guard.session_guard('one') as same:
            assert not same
        with guard.session_guard('two') as other:
            assert other


def test_guard_releases_after_exception(tmp_path, monkeypatch):
    monkeypatch.setattr(guard.tempfile, 'gettempdir', lambda: str(tmp_path))
    with pytest.raises(RuntimeError), guard.session_guard('one') as acquired:
        assert acquired
        raise RuntimeError('test only')
    with guard.session_guard('one') as acquired:
        assert acquired


def test_guard_serializes_across_processes(tmp_path, monkeypatch):
    monkeypatch.setattr(guard.tempfile, 'gettempdir', lambda: str(tmp_path))
    session = str(uuid4())
    env = os.environ.copy()
    for name in ('TMP', 'TEMP', 'TMPDIR'):
        env[name] = str(tmp_path)
    command = [sys.executable, '-c',
               'from app.core.session_guard import session_guard; import sys\n'
               'with session_guard(sys.argv[1]) as acquired: print("free" if acquired else "busy")', session]
    with guard.session_guard(session) as acquired:
        assert acquired
        child = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10, check=True)
        assert child.stdout.strip() == 'busy'
    child = subprocess.run(command, env=env, capture_output=True, text=True, timeout=10, check=True)
    assert child.stdout.strip() == 'free'

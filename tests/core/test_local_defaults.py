"""Values that used to be written at each call site: Ollama's address, model and program from .env, one timezone,
one text limit per kind."""
from __future__ import annotations

import pathlib

import pytest

from app.contracts.schedule import ScheduleEvent
from app.core import clock
from app.core.models import ollama as ollama_setup
from app.core.models import router as model_router

ROOT = pathlib.Path(__file__).resolve().parents[2]


@pytest.mark.parametrize("value, expected", [
    ("", model_router.DEFAULT_OLLAMA_BASE),
    ("http://127.0.0.1:11500", "http://127.0.0.1:11500/v1"),
    ("http://localhost:11500/v1/", "http://localhost:11500/v1"),
    ("http://192.168.1.5:11434/v1", model_router.DEFAULT_OLLAMA_BASE),   # not this computer
    ("http://127.0.0.1/v1", model_router.DEFAULT_OLLAMA_BASE),           # no port
    ("ftp://127.0.0.1:11434", model_router.DEFAULT_OLLAMA_BASE),
    ("http://127.0.0.1:99999", model_router.DEFAULT_OLLAMA_BASE),        # port out of range
])
def test_ollama_base_from_env(monkeypatch, value, expected):
    monkeypatch.setenv("OLLAMA_BASE_URL", value)
    assert model_router._ollama_base_from_env() == expected


def test_ollama_is_started_on_the_configured_port(monkeypatch):
    monkeypatch.setattr(model_router, "OLLAMA_BASE", "http://127.0.0.1:11500/v1")
    assert ollama_setup.launch_env()["OLLAMA_HOST"] == "127.0.0.1:11500"
    monkeypatch.setattr(model_router, "OLLAMA_BASE", "http://[::1]:11500/v1")
    assert ollama_setup.launch_env()["OLLAMA_HOST"] == "[::1]:11500"


def test_one_timezone():
    assert ScheduleEvent.model_fields["timezone"].default == clock.LOCAL_TZ_NAME
    assert clock.LOCAL_TZ.utcoffset(None).total_seconds() == 7 * 3600 and clock.LOCAL_UTC_OFFSET == "+07:00"
    for folder in ("app", "skills", "desktop", "mcp_servers"):  # the MCP server's own tests may pin +07:00
        for path in (ROOT / folder).rglob("*.py"):
            if path.name == "clock.py" or path.parts[-3:-1] == ("app", "contracts") or "tests" in path.parts:
                continue
            text = path.read_text(encoding="utf-8")
            assert "Asia/Ho_Chi_Minh" not in text and '+07:00"' not in text, path


def test_no_text_limit_written_at_a_call_site():
    for folder in ("app", "skills", "mcp_servers"):
        for path in (ROOT / folder).rglob("*.py"):
            text = path.read_text(encoding="utf-8")
            assert "[:3000]" not in text and "[:30000]" not in text, path

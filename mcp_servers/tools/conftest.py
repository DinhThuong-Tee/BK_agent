"""Tool tests never touch the student's real data: what the tools read or write moves to a temporary folder (as
tests/conftest.py does for the app's tests). Add a path here when a tool reads a new store."""
from __future__ import annotations

import pytest


@pytest.fixture(autouse=True)
def _isolate_tool_data(tmp_path, monkeypatch):
    from mcp_servers.services.academic_registration import timetable
    from app.skill_runtime.personal_calendar import calendar_store
    from mcp_servers.services.study_profile import private_graph
    from mcp_servers.services.wayfinding import render

    monkeypatch.setattr(render, "OUT", tmp_path / "wayfinding" / "out")
    monkeypatch.setattr(private_graph, "DB_PATH", tmp_path / "private_graph.sqlite3")
    monkeypatch.setattr(calendar_store, "DB_PATH", tmp_path / "telegram-calendar.sqlite3")
    monkeypatch.setattr(timetable, "FOLDER", tmp_path / "tkb")  # the term's timetable files (data/tkb)
    timetable._cache.clear()
    from mcp_servers.services.computer_files import places

    monkeypatch.setattr(places, "SETTING", tmp_path / "computer-files.json")
    monkeypatch.setattr(places, "OLD_SETTING", tmp_path / "work-folder.json")
    monkeypatch.setattr(places, "closed", lambda: [])  # a temp folder sits in AppData
    monkeypatch.setattr(places, "users", lambda: None)
    monkeypatch.setattr(places, "starts", lambda: [])


@pytest.fixture(autouse=True)
def _switches_on(monkeypatch):
    """Each tool's own tests run it as if the student had switched its server on (R6); test_switches.py checks off."""
    from mcp_servers.core import switches

    monkeypatch.setattr(switches, "is_on", lambda root, server: True)

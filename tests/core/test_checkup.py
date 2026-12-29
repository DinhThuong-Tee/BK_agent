"""«Kiểm tra máy» (app/core/checkup.py): what each part says, and the buttons that mend one."""
from __future__ import annotations

from datetime import date, timedelta
from types import SimpleNamespace

import pytest
from fastapi.testclient import TestClient

from app.core import address, checkup
from app.main import app

client = TestClient(app, base_url=address.app_url())
CLICK = {"Origin": address.app_url()}


@pytest.fixture(autouse=True)
def well(monkeypatch):
    """A computer where everything works."""
    monkeypatch.setattr(checkup.models, "readiness", lambda: {"router": True, "ready": True, "ollama": None, "default_is_ollama": False})
    monkeypatch.setattr(checkup.models, "summary", lambda: {"agent": "DeepSeek"})
    monkeypatch.setattr(checkup.server_link, "readiness", lambda: {"ready": True, "tools": ["a", "b"], "rejected": []})
    monkeypatch.setattr(checkup.search_model, "state", lambda: SimpleNamespace(phase="ready", message="", done_mb=487, total_mb=487))
    monkeypatch.setattr(checkup.google_calendar, "status", lambda: {"connected": True, "expired": False})
    monkeypatch.setattr(checkup.shutil, "disk_usage", lambda _: SimpleNamespace(free=90 * checkup.GB))


def test_every_part_is_well():
    parts = client.get("/v1/checkup").json()
    assert [part["id"] for part in parts] == list(checkup.PARTS) and {part["state"] for part in parts} == {"ok"}


@pytest.mark.parametrize("readiness, said", [
    ({"router": True, "ready": False, "default_is_ollama": False, "ollama": None}, "Chưa có model nào dùng được"),
    ({"router": True, "ready": False, "default_is_ollama": True, "ollama": {"state": "no_model"}}, "chưa có model"),
    ({"router": True, "ready": False, "default_is_ollama": True, "ollama": {"state": "not_running"}}, "chưa chạy")])
def test_a_model_that_cannot_answer(monkeypatch, readiness, said):
    monkeypatch.setattr(checkup.models, "readiness", lambda: readiness)
    part = checkup.look("model")
    assert part.state == "bad" and said in part.text and part.fix.href == "/settings/models"


def test_what_the_student_has_not_set_up_is_no_fault(monkeypatch):
    monkeypatch.setattr(checkup.google_calendar, "status", lambda: {"connected": False, "expired": False})
    monkeypatch.setattr(checkup.search_model, "state", lambda: SimpleNamespace(phase="missing", message="", done_mb=0, total_mb=487))
    assert checkup.look("google").state == checkup.look("search").state == "off"
    monkeypatch.setattr(checkup.google_calendar, "status", lambda: {"connected": False, "expired": True})
    assert checkup.look("google").state == "bad"


@pytest.mark.parametrize("free, state", [(0.5, "bad"), (2, "warn"), (10, "ok")])
def test_the_disk(monkeypatch, free, state):
    monkeypatch.setattr(checkup.shutil, "disk_usage", lambda _: SimpleNamespace(free=free * checkup.GB))
    assert checkup.look("disk").state == state


@pytest.mark.parametrize("days, state", [(3, "ok"), (300, "warn")])
def test_regulations_nobody_has_updated_for_long(monkeypatch, days, state):
    made = date.today() - timedelta(days=days)
    monkeypatch.setattr(checkup.paths, "CORPUS_VERSION", f"{made:%Y.%m.%d}")
    part = checkup.look("regulations")
    assert part.state == state and f"{made:%d/%m/%Y}" in part.text


def test_one_part_that_cannot_be_looked_at_does_not_hide_the_others(monkeypatch):
    def broken():
        raise OSError("gone")
    monkeypatch.setattr(checkup.google_calendar, "status", broken)
    states = {part["id"]: part["state"] for part in client.get("/v1/checkup").json()}
    assert states.pop("google") == "bad" and set(states.values()) == {"ok"}


def test_the_button_opens_the_tool_server_again(monkeypatch):
    monkeypatch.setattr(checkup.server_link, "readiness", lambda: None)
    assert checkup.look("tools").fix.label == "Mở lại"

    def restart():
        monkeypatch.setattr(checkup.server_link, "readiness", lambda: {"ready": True, "tools": ["a"], "rejected": []})
    monkeypatch.setitem(checkup.FIXES, "tools", restart)
    assert client.post("/v1/checkup/tools", json={}, headers=CLICK).json()["state"] == "ok"


def test_only_a_click_on_the_page_mends_and_only_what_has_a_button(monkeypatch):
    monkeypatch.setitem(checkup.FIXES, "tools", lambda: pytest.fail("not from a program"))
    assert client.post("/v1/checkup/tools", json={}).status_code == 403
    assert client.post("/v1/checkup/disk", json={}, headers=CLICK).status_code == 404


def test_the_report_holds_the_check():
    answer = client.get("/v1/checkup/report")
    assert answer.headers["content-type"].startswith("text/plain") and "[ok] Ổ đĩa: Còn 90,0 GB trống." in answer.text

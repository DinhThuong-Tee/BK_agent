"""The page's side: the switch, «Hoàn tác», an edited copy looked at, saved through the window's Save dialog or dropped
(app/core/computer_files_routes.py, desktop/bridge.py ``save_copy``)."""
from __future__ import annotations

from urllib.parse import quote

import pytest
from fastapi.testclient import TestClient

from app.core import file_changes, file_copies
from app.core.documents import office
from app.main import app
from desktop import bridge
from mcp_servers.services.computer_files import places
from tests.files import made
from tests.files.test_file_changes import delete, hashes, plan

PAGE = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client(monkeypatch):
    monkeypatch.setattr(office, "_installed", lambda program: False)
    with TestClient(app) as http:
        yield http


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "mon-hoc"
    place.mkdir()
    (place / "a.pdf").write_bytes(made.pdf(["The teacher is strict", "x"], ["two"]))
    places.switch(True)
    return place


@pytest.fixture
def copy(root):
    return file_copies.make("Sửa một chữ", f"{places.real(root)}/a.pdf", [{"old": "strict", "new": "kind"}])


def test_the_switch(client):
    state = client.get("/v1/files").json()
    assert state == {"on": False, "drives": places.drives(), "changes": [], "copies": []}
    assert client.post("/v1/files/on", json={}, headers=PAGE).json()["on"] and places.allowed()
    assert not client.post("/v1/files/off", json={}, headers=PAGE).json()["on"] and not places.allowed()


def test_only_the_apps_own_page_may_change_anything(client, copy):
    places.switch(False)
    for headers in ({}, {"Origin": "https://evil.example"}, {**PAGE, "Sec-Fetch-Site": "cross-site"}):
        for path in ("on", "changes/0123456789abcdef/undo", f"copies/{copy['id']}/discard"):
            assert client.post(f"/v1/files/{path}", json={}, headers=headers).status_code == 403
    assert not places.allowed() and file_copies.recent()


def test_undo_from_the_page(client, root):
    before = hashes(root)
    done = file_changes.apply(plan(root, "Xóa", [delete("a.pdf")]))
    assert [(change["id"], change["state"]) for change in client.get("/v1/files").json()["changes"]] == [(done["id"], "done")]
    url = f"/v1/files/changes/{done['id']}/undo"
    (root / "a.pdf").write_text("tệp mới", encoding="utf-8")
    assert client.post(url, json={}, headers=PAGE).status_code == 409
    (root / "a.pdf").unlink()
    assert client.post(url, json={}, headers=PAGE).json()["state"] == "undone" and hashes(root) == before
    assert client.post(url.replace(done["id"], "0" * 16), json={}, headers=PAGE).status_code == 404


def test_a_copy_is_looked_at_and_dropped(client, root, copy):
    before, url = hashes(root), f"/v1/files/copies/{copy['id']}"
    assert [found["id"] for found in client.get("/v1/files").json()["copies"]] == [copy["id"]]
    details = client.get(url).json()
    assert details["name"] == "a (bản sửa).pdf" and {"kind": "add", "text": "The teacher is kind", "old": None, "new": 2} in details["lines"]
    assert client.get(f"{url}/view").json() == {"pages": 2, "text": "", "note": ""} == client.get(f"{url}/view?side=old").json()
    page = client.get(f"{url}/pages/0?width=300")
    assert page.headers["content-type"] == "image/png" and page.content != client.get(f"{url}/pages/0?width=300&side=old").content
    for wrong, status in (("pages/2", 404), ("pages/-1", 404), ("pages/0?width=9000", 422), ("pages/0?side=x", 422)):
        assert client.get(f"{url}/{wrong}").status_code == status, wrong
    saved = client.get(f"{url}/download")
    assert saved.content == file_copies.data(copy["id"]) and quote("a (bản sửa).pdf", safe="") in saved.headers["content-disposition"]
    assert client.post(f"{url}/discard", json={}, headers=PAGE).json()["copies"] == []
    assert client.post(f"{url}/discard", json={}, headers=PAGE).status_code == 200  # dropped already
    assert all(client.get(url + rest).status_code == 404 for rest in ("", "/view", "/pages/0", "/download")) and hashes(root) == before


def test_the_window_saves_a_copy_where_the_student_says(root, copy, monkeypatch):
    asked, front = [], []
    target = {"path": str(root / "a (bản sửa).pdf")}
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or target["path"])
    monkeypatch.setattr(bridge, "_mark_from_outside", lambda path: front.append(path))
    before = hashes(root)
    assert api.save_copy(copy["id"]) == {"path": target["path"], "error": ""} and asked == ["a (bản sửa).pdf"]
    assert (root / "a (bản sửa).pdf").read_bytes() == file_copies.data(copy["id"])
    target["path"] = str(root / "a.pdf")
    assert "tệp gốc" in api.save_copy(copy["id"])["error"]
    target["path"] = None
    assert api.save_copy(copy["id"]) == {"path": "", "error": ""}  # cancelled
    assert before.items() <= hashes(root).items()
    for bad in ("../x", "", None, 5):
        assert api.save_copy(bad) == {"path": "", "error": file_copies.GONE}

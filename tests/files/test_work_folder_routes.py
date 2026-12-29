"""The page's side: choosing in Windows' dialog only, giving up, «Hoàn tác» (app/core/work_folder_routes.py)."""
from __future__ import annotations

import threading

import pytest
from fastapi.testclient import TestClient

from app.core import file_changes, folder_picker
from app.main import app
from desktop import bridge
from mcp_servers.services.work_folder import folder

PAGE = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client():
    with TestClient(app) as http:
        yield http
    folder_picker.register(None)


@pytest.fixture
def place(tmp_path):
    found = tmp_path / "mon-hoc"
    found.mkdir()
    return found


def test_the_folder_comes_from_the_dialog(client, place):
    assert client.get("/v1/work-folder").json() == {"folder": None, "problem": None, "can_choose": False, "changes": []}
    assert client.post("/v1/work-folder/choose", json={}, headers=PAGE).status_code == 409  # no window
    folder_picker.register(lambda: str(place))
    assert client.post("/v1/work-folder/choose", json={"path": "C:\\Windows"}, headers=PAGE).json() == {"path": folder.real(place), "error": ""}
    state = client.get("/v1/work-folder").json()
    assert state["folder"] == folder.real(place) and state["can_choose"] and state["problem"] is None
    folder_picker.register(lambda: None)  # cancelled: the old one stays
    assert client.post("/v1/work-folder/choose", json={}, headers=PAGE).json() == {"path": "", "error": ""}
    folder_picker.register(lambda: "C:\\")
    assert "cả ổ đĩa" in client.post("/v1/work-folder/choose", json={}, headers=PAGE).json()["error"]
    assert folder.chosen() == folder.real(place)
    place.rmdir()
    assert "Không thấy" in client.get("/v1/work-folder").json()["problem"]
    assert client.post("/v1/work-folder/clear", json={}, headers=PAGE).json()["folder"] is None


def test_only_the_apps_own_page_may_change_anything(client, place):
    folder_picker.register(lambda: str(place))
    for headers in ({}, {"Origin": "https://evil.example"}, {**PAGE, "Sec-Fetch-Site": "cross-site"}):
        for path in ("choose", "clear", "changes/0123456789abcdef/undo"):
            assert client.post(f"/v1/work-folder/{path}", json={}, headers=headers).status_code == 403
    assert folder.chosen() is None


def test_one_dialog_at_a_time(place):
    opened, close = threading.Event(), threading.Event()
    folder_picker.register(lambda: opened.set() or close.wait(5) and None)
    first = threading.Thread(target=folder_picker.pick)
    first.start()
    try:
        assert opened.wait(5)
        with pytest.raises(folder_picker.Unavailable, match="đang mở"):
            folder_picker.pick()
    finally:
        close.set()
        first.join()
        folder_picker.register(None)


def test_the_bridge_opens_the_same_dialog(place):
    api = bridge.DesktopApi()
    assert "dưới dạng app" in api.pick_folder()["error"]

    class Window:
        def create_file_dialog(self, kind):
            shown.append(kind)
            return (str(place),)

    shown: list = []
    folder_picker.register(bridge.folder_dialog(Window(), lambda: shown.append("front")))
    try:
        assert api.pick_folder() == {"path": folder.real(place), "error": ""}
    finally:
        folder_picker.register(None)
    assert shown[0] == "front" and len(shown) == 2

    def broken():
        raise RuntimeError("no window")

    folder_picker.register(broken)
    try:
        assert api.pick_folder() == {"path": "", "error": folder_picker.FAILED}
    finally:
        folder_picker.register(None)


def test_undo_from_the_page(client, place):
    folder.choose(place)
    done = file_changes.apply(file_changes.plan("Tạo", [{"path": "a.txt", "action": "create", "content": "x"}]))
    listed = client.get("/v1/work-folder").json()["changes"]
    assert [(change["id"], change["state"]) for change in listed] == [(done["id"], "done")]
    url = f"/v1/work-folder/changes/{done['id']}/undo"
    (place / "a.txt").write_text("sửa tiếp", encoding="utf-8")
    assert client.post(url, json={}, headers=PAGE).status_code == 409
    (place / "a.txt").write_text("x", encoding="utf-8")
    assert client.post(url, json={}, headers=PAGE).json()["state"] == "undone" and not (place / "a.txt").exists()
    assert client.post(url.replace(done["id"], "0" * 16), json={}, headers=PAGE).status_code == 404

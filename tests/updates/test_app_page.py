"""The routes of the page «Ứng dụng» (app/core/app_page.py): what they refuse, and that nothing of the student's is touched
before the app opens again."""
import json
import time
import zipfile

import pytest
from fastapi.testclient import TestClient

from app.core import app_page, backup, desktop_events, paths
from app.core.chat import api as chat_api
from app.core.mcp import approvals
from app.core.updates import opening, service
from app.main import app
from tests.updates.test_backup import archive, write_all

PAGE = {"Origin": "http://127.0.0.1:8000"}
CHANGES = [("PUT", "/v1/updates", {"auto": False}), ("POST", "/v1/updates/check", {}), ("POST", "/v1/updates/install", {}), ("POST", "/v1/app/reopen", {}),
           ("POST", "/v1/data/restore", {"name": "x"}), ("POST", "/v1/data/erase", {})]


@pytest.fixture
def client(home, monkeypatch):
    client = TestClient(app, base_url="http://127.0.0.1:8000", headers=PAGE)
    client.opened = []
    monkeypatch.setattr(app_page, "ANSWER_FIRST", 0.01)
    monkeypatch.setattr(desktop_events, "_opener", lambda: client.opened.append(1))
    return client


def opened_again(client):
    for _ in range(100):
        if client.opened:
            return True
        time.sleep(0.01)
    return False


@pytest.mark.parametrize("method, path, body", CHANGES)
def test_from_the_repo_nothing_can_be_changed(client, home, monkeypatch, method, path, body):
    monkeypatch.setattr(paths, "PACKAGED", False)
    answer = client.request(method, path, json=body)
    assert answer.status_code == 409 and "bản BK-Agent đã cài" in answer.json()["detail"]
    assert client.get("/v1/data").json()["here"] is False and client.get("/v1/data/export").status_code == 409
    assert not client.opened and not backup.ASKED.exists()
    with pytest.raises(RuntimeError):
        backup.ask_for("erase")
    backup.ASKED.write_text('{"do": "erase"}', encoding="utf-8")
    (home / "data" / "a.json").write_text("{}")
    assert backup.do_what_was_asked() == "" and (home / "data" / "a.json").exists()


@pytest.mark.parametrize("method, path, body", CHANGES)
def test_another_site_cannot_change_anything(client, method, path, body):
    assert client.request(method, path, json=body, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.request(method, path, content=json.dumps(body), headers={"Content-Type": "text/plain"}).status_code in (403, 415)
    assert client.get("/v1/data/export", headers={"Origin": "http://evil.example"}).status_code == 403
    assert not client.opened and not backup.ASKED.exists()


@pytest.mark.parametrize("path, body", [(path, body) for method, path, body in CHANGES if method == "POST" and path != "/v1/updates/check"])
def test_the_app_is_not_closed_while_it_works_or_waits(client, monkeypatch, path, body):
    monkeypatch.setitem(chat_api.RUNNING, "a", object())
    assert "đang trả lời" in client.post(path, json=body).json()["detail"]
    chat_api.RUNNING.pop("a")
    monkeypatch.setattr(approvals, "waiting", lambda: [{"id": "1"}])
    assert "chờ bạn duyệt" in client.post(path, json=body).json()["detail"]
    assert not client.opened and not backup.ASKED.exists()


def test_the_button_says_why_there_is_nothing_to_install(client):
    answer = client.post("/v1/updates/install", json={})
    assert answer.status_code == 409 and "Chưa có bản mới" in answer.json()["detail"]
    assert client.put("/v1/updates", json={"auto": False}).json()["auto"] is False and service._read() == {"auto": False}


def test_reopening_needs_the_desktop_app(client, monkeypatch):
    assert client.post("/v1/app/reopen", json={}).status_code == 202 and opened_again(client)
    monkeypatch.setattr(desktop_events, "_opener", None)
    for path in ("/v1/app/reopen", "/v1/data/erase"):
        assert client.post(path, json={}).status_code == 409
    assert not backup.ASKED.exists()


def test_the_page_lists_what_there_is(client, home):
    write_all(home)
    backup.keep_copy("trước khi lên bản 1.1.0")
    found = client.get("/v1/data").json()
    assert found["here"] and found["folder"] == str(home) and set(found["mb"]) == set(backup.sizes())
    assert [(copy["why"], copy["app"], copy["files"]) for copy in found["copies"]] == [("trước khi lên bản 1.1.0", "1.0.0", 6)]


def test_an_export_can_be_put_back(client, home, tmp_path):
    write_all(home)
    answer = client.get("/v1/data/export")
    assert answer.headers["content-type"] == "application/zip" and "BK-Agent-" in answer.headers["content-disposition"]
    seen = client.post("/v1/data/upload", content=answer.content, headers={"Content-Type": "application/zip"}).json()
    assert seen["files"] == 6 and seen["app"] == "1.0.0"
    before = backup.UPLOADED.read_bytes()
    assert not backup.ASKED.exists() and not client.opened  # only looked into
    assert client.post("/v1/data/restore", json={"name": seen["name"]}).status_code == 202
    assert opened_again(client) and json.loads(backup.ASKED.read_text()) == {"do": "restore", "archive": seen["name"]}
    assert before == answer.content
    (home / "data" / "personalization.json").write_text("sau", encoding="utf-8")
    assert backup.do_what_was_asked() == ""
    assert (home / "data" / "personalization.json").read_text(encoding="utf-8") == "{}" and not backup.UPLOADED.exists()


def test_a_file_that_is_no_copy_is_refused_and_not_kept(client, tmp_path):
    zip_type = {"Content-Type": "application/zip"}
    evil = archive(tmp_path / "a.zip", ["../../evil.exe"]).read_bytes()
    for content, status in ((b"not a zip", 422), (evil, 422)):
        assert client.post("/v1/data/upload", content=content, headers=zip_type).status_code == status
        assert not backup.UPLOADED.exists()
    assert client.post("/v1/data/upload", content=evil, headers={"Content-Type": "text/plain"}).status_code == 415
    assert client.post("/v1/data/upload", content=evil, headers={**zip_type, "Origin": "http://evil.example"}).status_code == 403


@pytest.mark.parametrize("limit, status", [(10, 413)])
def test_a_huge_file_is_cut_off(client, monkeypatch, limit, status):
    monkeypatch.setattr(app_page, "MAX_UPLOAD", limit)
    assert client.post("/v1/data/upload", content=b"x" * 100, headers={"Content-Type": "application/zip"}).status_code == status
    assert not backup.UPLOADED.exists()


@pytest.mark.parametrize("name", ["../data/chat.sqlite3", "khong-co.zip", "C:\\a.zip", ""])
def test_only_a_listed_copy_is_put_back(client, home, name):
    write_all(home)
    assert client.post("/v1/data/restore", json={"name": name}).status_code == 404
    assert not client.opened and not backup.ASKED.exists()


def test_a_kept_copy_that_broke_is_refused(client, home):
    write_all(home)
    copy = backup.keep_copy("a")
    with zipfile.ZipFile(copy, "w") as package:
        package.writestr("x", "y")
    assert client.post("/v1/data/restore", json={"name": copy.name}).status_code == 422
    assert client.get("/v1/data").json()["copies"] == [] and not client.opened


def test_erasing_waits_for_the_next_opening(client, home):
    write_all(home)
    assert client.post("/v1/data/erase", json={}).status_code == 202 and opened_again(client)
    assert (home / "data" / "chat.sqlite3").exists()
    assert backup.do_what_was_asked() == "" and not (home / "data" / "chat.sqlite3").exists()


def test_a_page_that_reached_the_server_ends_the_count_of_failed_openings(client):
    for _ in range(2):
        opening.begin(pytest.fail)
    assert opening.read()["failed"] == 2
    client.get("/v1/app")
    assert opening.read()["failed"] == 0

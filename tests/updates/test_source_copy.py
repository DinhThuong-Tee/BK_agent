"""The version shown by the app run from the repo (app/core/source_copy.py)."""
import json

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import paths, source_copy
from app.core.updates import feed
from app.main import app

LOCAL = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "version.json").write_text(json.dumps({"app": "0.2.0", "corpus": "2026.12.29", "updates": {"url": "https://x.test/latest.json", "keys": ["k"]}}), encoding="utf-8")
    (tmp_path / "whats_new.md").write_text("# Có gì mới\n\nLời dẫn.\n\n## 0.2.0\n\n- Sửa lịch\n\n## 0.1.0\n\n- Bản đầu\n", encoding="utf-8")
    monkeypatch.setattr(source_copy, "RELEASE", tmp_path)
    monkeypatch.setattr(paths, "PACKAGED", False)
    return TestClient(app)


def published(version):
    return lambda url, keys: feed.Feed(app=feed.Offer(version=version, url="https://x.test/a.exe", size=1, sha256="0" * 64, notes="- Mới"))


def test_it_says_which_version_and_commit_the_folder_holds(client, monkeypatch):
    monkeypatch.setattr(source_copy, "_commit", lambda: ("abc1234", None))
    assert client.get("/v1/app/source").json() == {"version": "0.2.0", "corpus": "2026.12.29", "commit": "abc1234", "committed_at": None, "news": "- Sửa lịch"}


def test_without_git_or_release_files_the_page_still_answers(client, tmp_path, monkeypatch):
    monkeypatch.setattr(source_copy, "RELEASE", tmp_path / "none")
    monkeypatch.setattr(source_copy.subprocess, "run", lambda *a, **k: (_ for _ in ()).throw(FileNotFoundError()))
    assert client.get("/v1/app/source").json() == {"version": None, "corpus": None, "commit": None, "committed_at": None, "news": ""}


@pytest.mark.parametrize("version,newer", [("0.10.0", True), ("0.2.0", False), ("0.1.9", False)])
def test_the_check_compares_with_what_is_published(client, monkeypatch, version, newer):
    monkeypatch.setattr(feed, "fetch", published(version))
    assert client.post("/v1/app/source/check", json={}, headers=LOCAL).json() == {"version": version, "newer": newer, "notes": "- Mới"}


@pytest.mark.parametrize("error,words", [(httpx.ConnectError("x"), "không kết nối được"), (feed.Untrusted("x"), "không có chữ ký")])
def test_a_check_that_fails_says_why(client, monkeypatch, error, words):
    monkeypatch.setattr(feed, "fetch", lambda *a: (_ for _ in ()).throw(error))
    answer = client.post("/v1/app/source/check", json={}, headers=LOCAL)
    assert answer.status_code == 502 and words in answer.json()["detail"]


def test_not_for_the_packaged_app_or_another_site(client, monkeypatch):
    assert client.post("/v1/app/source/check", json={}, headers={"Origin": "http://evil.example"}).status_code == 403
    monkeypatch.setattr(paths, "PACKAGED", True)
    assert client.get("/v1/app/source").status_code == 404

"""The React client serves every page at the site root since Phase 6 step F5 (docs/lich_su/improvement_plan.md)."""
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import web_routes
from app.main import app

PAGES = ("/", "/skills", "/connections", "/connections/google", "/projects", "/settings/files")


@pytest.fixture
def dist(tmp_path, monkeypatch):
    (tmp_path / "assets").mkdir()
    (tmp_path / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    (tmp_path / "assets" / "index-abc.js").write_text("console.log(1)", encoding="utf-8")
    (tmp_path / "secret.txt").write_text("không được lộ", encoding="utf-8")
    monkeypatch.setattr(web_routes, "DIST_DIR", tmp_path)
    return tmp_path


def test_pages_get_index_and_assets_are_files(dist):
    client = TestClient(app)
    for path in PAGES + ("/?project_id=abc",):
        response = client.get(path)
        assert response.status_code == 200 and "id=root" in response.text, path
        assert response.headers["cache-control"] == "no-cache"
    asset = client.get("/assets/index-abc.js")
    assert asset.text == "console.log(1)" and "immutable" in asset.headers["cache-control"]
    assert client.get("/assets/missing.js").status_code == 404


def test_no_file_outside_the_assets_is_served(dist):
    client = TestClient(app)
    for path in ("/assets/..%2Fsecret.txt", "/assets/%2E%2E/secret.txt", "/secret.txt"):
        assert "không được lộ" not in client.get(path).text, path


def test_unknown_project_is_a_404(dist):
    response = TestClient(app).get(f"/projects/{uuid4()}")
    # F081: still a 404, but the client page (its own Vietnamese "not found"), not raw JSON.
    assert response.status_code == 404 and "id=root" in response.text


def test_missing_build_is_explained_in_vietnamese(tmp_path, monkeypatch):
    monkeypatch.setattr(web_routes, "DIST_DIR", tmp_path / "missing")
    response = TestClient(app).get("/")
    # F081: a person opened this in a browser, so a Vietnamese HTML page rather than raw JSON.
    assert response.status_code == 503 and "npm run build" in response.text
    assert response.headers["content-type"].startswith("text/html")


def test_old_addresses_still_work(dist):
    client = TestClient(app)
    # /next/… was the client's address during the migration; the query string survives (OAuth ?google=…).
    moved = client.get("/next/connections?google=connected", follow_redirects=False)
    assert (moved.status_code, moved.headers["location"]) == (307, "/connections?google=connected")
    assert client.get("/next", follow_redirects=False).headers["location"] == "/"
    # F064: "/next//evil.example" must stay on this site, not redirect protocol-relative to another host.
    for trick in ("/next//evil.example", "/next/%5C%5Cevil.example", "/next/%2F%2Fevil.example"):
        assert client.get(trick, follow_redirects=False).headers["location"] == "/evil.example", trick
    for retired in ("/planner", "/requests"):
        assert client.get(retired, follow_redirects=False).headers["location"] == "/"
    for removed in ("/legacy", "/static/chat.js", "/static/styles.css"):  # the old pages are gone (step F7)
        assert client.get(removed).status_code == 404, removed
    assert client.get("/v1/chat/sessions").headers["content-type"].startswith("application/json")

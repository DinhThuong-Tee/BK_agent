"""The first page of an installed app (docs/packaging_plan.md 8d): GET / leads to /welcome until the student leaves it."""
import pytest
from fastapi.testclient import TestClient

from app import web_routes
from app.core import about, paths
from app.main import app

LOCAL = {"Origin": "http://127.0.0.1:8000"}


@pytest.fixture
def client(tmp_path, monkeypatch):
    (tmp_path / "index.html").write_text("<div id=root></div>", encoding="utf-8")
    monkeypatch.setattr(web_routes, "DIST_DIR", tmp_path)
    monkeypatch.setattr(about, "WELCOMED", tmp_path / "data" / "welcomed")
    monkeypatch.setattr(paths, "PACKAGED", True)
    return TestClient(app, follow_redirects=False)


def test_an_installed_app_opens_on_it_until_it_is_left(client):
    first = client.get("/?new=1")
    assert (first.status_code, first.headers["location"], first.headers["cache-control"]) == (307, "/welcome", "no-store")
    assert client.get("/welcome").status_code == 200
    assert client.get("/settings/models").status_code == 200  # only the home page leads there
    assert client.post("/v1/app/welcomed", json={}, headers=LOCAL).status_code == 204
    assert client.get("/?new=1").status_code == 200
    assert client.get("/welcome").status_code == 200  # still there, for the parts skipped


def test_run_from_the_repo_there_is_no_first_page(client, monkeypatch):
    monkeypatch.setattr(paths, "PACKAGED", False)
    assert client.get("/").status_code == 200


def test_another_site_cannot_dismiss_it(client):
    assert client.post("/v1/app/welcomed", json={}, headers={"Origin": "http://evil.example"}).status_code == 403
    assert client.get("/").status_code == 307

"""OAuth client settings added from the app (Google Calendar, Gmail) instead of copying a file into data/.

The checks name what to fix in Vietnamese; the saved copy is encrypted (DPAPI on Windows) and only keeps the id and
secret; the hand-copied plain file still works and is retired to *.json.old by an upload."""
from __future__ import annotations

import json
import os

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core.oauth import clients as oauth_clients
from app.core.oauth.clients import ClientConfigError
from app.skill_runtime.connections import google_calendar as google
from app.skill_runtime.student_requests import mail_providers, mail_send

CAL_URI = google.redirect_uri()
GMAIL_URI = mail_providers.PROVIDERS["gmail"].redirect_uri


def downloaded(kind="web", uris=(CAL_URI,), client_id="123-abc.apps.googleusercontent.com", secret="GOCSPX-secret"):
    """The shape Google Cloud Console's "Download JSON" gives."""
    body = {"client_id": client_id, "project_id": "p", "auth_uri": "https://evil.example/auth",
            "token_uri": "https://evil.example/token", "client_secret": secret, "javascript_origins": []}
    if uris is not None:
        body["redirect_uris"] = list(uris)
    return {kind: body}


def app_client() -> TestClient:
    app = FastAPI()
    app.include_router(google.router)
    app.include_router(mail_send.router)
    return TestClient(app, base_url="http://127.0.0.1:8000")


# --- checks --------------------------------------------------------------------------------------------------------

def test_google_web_client_keeps_only_id_and_secret():
    assert oauth_clients.google_client(downloaded(), CAL_URI) == {
        "web": {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "GOCSPX-secret"}}


@pytest.mark.parametrize("config, words", [
    (downloaded(uris=["http://localhost:8000/v1/google/callback"]), CAL_URI),
    (downloaded(uris=None), "Authorized redirect URI"),
    (downloaded(client_id="not-google"), "Client ID"),
    (downloaded(secret=""), "client secret"),
    (downloaded(secret="has space"), "client secret"),
    ({"type": "service_account", "private_key": "x"}, "không phải tệp OAuth client"),
    (["web"], "định dạng"),
    ({"web": {"client_id": "a" * 30_000}}, "quá lớn"),
])
def test_google_client_problems_say_what_to_fix(config, words):
    with pytest.raises(ClientConfigError) as error:
        oauth_clients.google_client(config, CAL_URI)
    assert words in str(error.value)


def test_a_desktop_client_needs_no_redirect_and_a_web_client_its_own():
    for uri in (CAL_URI, GMAIL_URI):
        assert "installed" in oauth_clients.google_client(downloaded(kind="installed", uris=["http://localhost"]), uri)
    with pytest.raises(ClientConfigError, match="gmail/callback"):
        oauth_clients.google_client(downloaded(uris=[CAL_URI]), GMAIL_URI)


def test_saved_encrypted_and_preferred_over_the_hand_copied_file(tmp_path):
    plain = tmp_path / "google-calendar-client.json"
    assert not oauth_clients.exists(plain) and oauth_clients.load(plain) is None
    plain.write_text(json.dumps({"web": {"client_id": "old"}}), encoding="utf-8")
    assert oauth_clients.exists(plain) and oauth_clients.load(plain) == {"web": {"client_id": "old"}}

    oauth_clients.save(plain, {"web": {"client_id": "new", "client_secret": "GOCSPX-private"}})
    assert not plain.exists() and (tmp_path / "google-calendar-client.json.old").is_file()
    stored = tmp_path / "google-calendar-client.bin"
    assert oauth_clients.load(plain) == {"web": {"client_id": "new", "client_secret": "GOCSPX-private"}}
    if os.name == "nt":
        assert b"GOCSPX-private" not in stored.read_bytes()  # DPAPI


# --- routes --------------------------------------------------------------------------------------------------------

def test_google_setup_page_upload_makes_calendar_configured():
    with app_client() as client:
        assert client.get("/v1/google/status").json()["configured"] is False
        refused = client.post("/v1/google/client", json={"config": downloaded(uris=[])})
        assert refused.status_code == 400 and CAL_URI in refused.json()["detail"]
        saved = client.post("/v1/google/client", json={"config": downloaded()})
        assert saved.status_code == 200 and "GOCSPX" not in saved.text
        assert client.get("/v1/google/status").json()["configured"] is True
    assert google.new_flow().client_config["client_id"] == "123-abc.apps.googleusercontent.com"
    assert google.new_flow().client_config["auth_uri"] == "https://accounts.google.com/o/oauth2/auth"  # never the file's


def test_the_packaged_apps_client_serves_until_the_student_adds_one(monkeypatch, tmp_path):
    """config/google-client.json, put there by scripts/release/build.py: type Desktop, shared by everyone."""
    monkeypatch.setattr(google, "SHARED_CLIENT", tmp_path / "google-client.json")
    assert google.client_file() is None
    google.SHARED_CLIENT.write_text(json.dumps(downloaded(kind="installed", uris=["http://localhost"], client_id="shared.apps.googleusercontent.com")), encoding="utf-8")
    with app_client() as client:
        assert client.get("/v1/google/status").json()["configured"] is True
        flow = google.new_flow()
        assert flow.client_config["client_id"] == "shared.apps.googleusercontent.com" and flow.redirect_uri == CAL_URI
        assert flow.client_config["token_uri"] == "https://oauth2.googleapis.com/token"  # never the file's
        assert client.post("/v1/google/client", json={"config": downloaded()}).status_code == 200
    assert google.new_flow().client_config["client_id"] == "123-abc.apps.googleusercontent.com"
    assert google.SHARED_CLIENT.is_file()


def test_upload_only_from_the_app_itself():
    with app_client() as client:
        for path in ("/v1/google/client", "/mail/gmail/client"):
            assert client.post(path, json={"config": downloaded()},
                               headers={"Origin": "https://evil.example"}).status_code == 403
            assert client.post(path, content=json.dumps({"config": downloaded()})).status_code == 415
    assert not oauth_clients.exists(google.CLIENT_FILE)


def test_mail_setup_from_the_connections_page():
    gmail = mail_providers.PROVIDERS["gmail"]
    with app_client() as client:
        assert not gmail.configured()
        assert client.post("/mail/gmail/client", json={"config": downloaded(uris=[GMAIL_URI])}).status_code == 200
        for gone in ("outlook", "yahoo"):  # Outlook was removed (owner, 2026-12-07)
            assert client.post(f"/mail/{gone}/client", json={"config": {}}).status_code == 404
    assert gmail.client() == {"client_id": "123-abc.apps.googleusercontent.com", "client_secret": "GOCSPX-secret"}
    assert list(mail_providers.PROVIDERS) == ["gmail"]


def test_calendar_task_sees_an_uploaded_client_as_configured():
    from app.skill_runtime.personal_calendar import task_calendar

    assert "Chưa cấu hình" in str(task_calendar.CalendarTaskMixin.need_google(None))
    oauth_clients.save(google.CLIENT_FILE, {"web": {"client_id": "x", "client_secret": "y"}})
    assert "Chưa cấu hình" not in str(task_calendar.CalendarTaskMixin.need_google(None))

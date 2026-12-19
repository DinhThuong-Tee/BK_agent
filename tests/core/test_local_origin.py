"""The app opened as http://localhost:8000 works; OAuth connects stay on 127.0.0.1 (plan item K1).

Before: require_loopback_origin accepted only http://127.0.0.1:<port>, so every POST from a page opened on
localhost (chat, projects, skills, attachments, calendar) got 403. Connecting Google or a mailbox must still start
on 127.0.0.1: the redirect URI is fixed there, and a state cookie set for localhost would not come back.
"""
from unittest.mock import patch

import pytest
from fastapi import HTTPException
from fastapi.testclient import TestClient
from starlette.requests import Request

from app.main import app
from app.core import http_guard
from app.skill_runtime.connections import google_calendar


def request(host: str, origin: str | None) -> Request:
    headers = [(b"host", host.encode()), (b"content-type", b"application/json")]
    if origin:
        headers.append((b"origin", origin.encode()))
    return Request({"type": "http", "method": "POST", "path": "/v1/chat", "headers": headers,
                    "scheme": "http", "server": (host.split(":")[0], 8000), "query_string": b""})


@pytest.mark.parametrize("origin", [None, "http://127.0.0.1:8000", "http://localhost:8000"])
def test_own_page_is_accepted_on_either_loopback_name(origin):
    http_guard.require_local_json(request("localhost:8000", origin))


@pytest.mark.parametrize("origin", ["http://evil.example", "http://localhost:9999", "https://127.0.0.1:8000"])
def test_other_origins_are_refused(origin):
    with pytest.raises(HTTPException) as caught:
        http_guard.require_local_json(request("localhost:8000", origin))
    assert caught.value.status_code == 403


@pytest.mark.parametrize("host", ["bk-agent.localhost", "bk-agent.localhost:8000", "localhost"])
def test_the_browser_address_accepts_its_own_page(host):
    http_guard.require_page_click(request(host, f"http://{host}"))


@pytest.mark.parametrize("host, origin", [
    ("bk-agent.localhost:8000", "http://bk-agent.localhost"),  # port 80 may belong to another program
    ("127.0.0.1:8000", "http://bk-agent.localhost"),
    ("bk-agent.localhost", "http://evil.localhost"),
    ("bk-agent.localhost", "http://127.0.0.1:3000"),
])
def test_the_browser_address_refuses_every_other_page(host, origin):
    with pytest.raises(HTTPException) as caught:
        http_guard.require_local_json(request(host, origin))
    assert caught.value.status_code == 403


@pytest.mark.parametrize("path, body", [("/v1/google/connect", {"return_to": "/connections"}),
                                        ("/v1/student-requests/mail/gmail/connect", None)])
def test_oauth_connect_from_localhost_points_to_127(path, body, monkeypatch):
    from types import SimpleNamespace
    from app.skill_runtime.student_requests import mail_send
    monkeypatch.setattr(mail_send, "settings", SimpleNamespace(student_mail_send_enabled=True))
    monkeypatch.setattr(mail_send.mail_providers, "begin", lambda provider: (_ for _ in ()).throw(
        AssertionError("no OAuth flow from localhost")))
    client = TestClient(app, base_url="http://localhost:8000")
    with patch.object(google_calendar, "new_flow", side_effect=AssertionError("no OAuth flow from localhost")):
        response = client.post(path, json=body or {}, headers={"Origin": "http://localhost:8000"})
    assert response.status_code == 409
    assert "http://127.0.0.1:8000" in response.json()["detail"]


@pytest.mark.parametrize("host, status", [("evil.example:8000", 400), ("localhost:8000", 307),
                                          ("bk-agent.localhost", 307), ("evil.localhost", 400), ("127.0.0.1:8000", 307)])
def test_a_foreign_host_cannot_read_the_api(host, status):
    """F002: a DNS-rebinding page sends its own Host; even a GET (chat history, IDs) must be refused."""
    client = TestClient(app)
    response = client.get("/planner", headers={"Host": host}, follow_redirects=False)
    assert response.status_code == status

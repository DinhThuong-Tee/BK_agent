"""app/core/entry.py: once the desktop shell turns the check on, only its window, the tabs opened from it and its own MCP
server get in (owner, 2026-12-30, C4)."""
from __future__ import annotations

import re
from pathlib import Path
from unittest.mock import Mock

import httpx
import pytest
from fastapi.testclient import TestClient

from app.core import address, entry
from app.core.mcp import server_link
from app.main import app
from desktop import bridge, shell
from mcp_servers.core import upstream

KEY = "k" * 40
WINDOW, BROWSER = "http://127.0.0.1:8000", "http://bk-agent.localhost"
PAGE = {"Accept": "text/html,application/xhtml+xml"}
SHOWN_BY_HAND = {  # what a program of this computer may read or call without the app's leave: add to it only with a reason
    "GET /enter/{key}", "GET /health", "GET /assets/{path:path}", "GET /v1/google/callback",
    "GET /v1/student-requests/mail/{provider_id}/callback", "GET /v1/desktop/oauth/{ticket}",
    "GET /mcp/{name}", "POST /mcp/{name}", "DELETE /mcp/{name}", "GET /v1/wayfinding/image/{image}"}


@pytest.fixture
def guarded():
    entry.guard(KEY)
    try:
        yield
    finally:
        entry.unguard()


def browser(base: str = BROWSER, **options) -> TestClient:
    return TestClient(app, base_url=base, follow_redirects=False, **options)


def test_without_the_desktop_shell_nothing_is_checked():
    assert browser().get("/v1/desktop/status").status_code == 200
    assert entry.window_path("/?new=1") == entry.browser_path("/?new=1") == "/?new=1"


def test_only_the_named_addresses_are_open(guarded):
    """Every route there is, so a new one is closed until somebody writes it down here."""
    client, open_ones = browser(), set()
    lines = (Path(__file__).parents[1] / "golden" / "routes.txt").read_text(encoding="utf-8").splitlines()
    assert len(lines) > 100
    for line in lines:
        method, path = line.split(" ", 1)
        answer = client.request(method, re.sub(r"\{[^}]+\}", "x", path))
        if answer.status_code != 401:
            open_ones.add(line)
    assert open_ones == SHOWN_BY_HAND - {"GET /enter/{key}"}  # that one itself says 401 to a wrong key


def test_a_page_says_how_to_come_in_and_the_api_answers_json(guarded):
    page = browser().get("/settings/app", headers=PAGE)
    assert page.status_code == 401 and "«Mở trên web»" in page.text and page.headers["cache-control"] == "no-store"
    answer = browser().get("/v1/chat/sessions")
    assert answer.status_code == 401 and "«Mở trên web»" in answer.json()["detail"]


def test_a_browser_link_works_once_and_soon(guarded, monkeypatch):
    link = entry.browser_path("/settings/personal?theme=dark&text=large")
    tab = browser()
    came_in = tab.get(link)
    assert came_in.status_code == 303 and came_in.headers["location"] == "/settings/personal?theme=dark&text=large"
    cookie = came_in.headers["set-cookie"].lower()
    assert "httponly" in cookie and "samesite=lax" in cookie and "domain" not in cookie and "max-age" not in cookie
    assert came_in.headers["referrer-policy"] == "no-referrer"
    assert tab.get("/v1/desktop/status").status_code == 200
    assert tab.get(link).status_code == 303  # the same tab, from its history: goes on
    other = browser()
    assert other.get(link).status_code == 401 and other.get("/v1/desktop/status").status_code == 401

    late = entry.browser_path("/")
    now = entry.time.monotonic()
    monkeypatch.setattr(entry.time, "monotonic", lambda: now + entry.TTL + 1)
    assert browser().get(late).status_code == 401


def test_the_window_may_load_its_link_again(guarded):
    link = entry.window_path("/?new=1")
    for _ in range(3):
        assert browser(WINDOW).get(link).headers["location"] == "/?new=1"


@pytest.mark.parametrize("to", ["//evil.example", "https://evil.example/", "/\\evil.example"])
def test_a_link_never_leads_to_another_site(guarded, to):
    assert browser().get(entry.browser_path(to)).headers["location"] == "/"


def test_an_app_opened_again_does_not_know_the_old_tabs(guarded):
    tab, unused = browser(), entry.browser_path("/")
    tab.get(entry.browser_path("/"))
    window = entry.window_path("/")
    entry.guard(KEY)
    assert tab.get("/v1/desktop/status").status_code == 401
    assert browser().get(unused).status_code == browser().get(window).status_code == 401


def test_two_copies_of_the_app_keep_their_own_cookie(guarded, monkeypatch):
    monkeypatch.setattr(address, "app_port", lambda: 51234)
    assert "bk_agent_51234=" in browser().get(entry.browser_path("/")).headers["set-cookie"]


@pytest.mark.parametrize("cookie", ["", "x", "đ", "None"])
def test_a_made_up_cookie_or_key_is_refused(guarded, cookie):
    sent = {"Cookie": f"{entry._cookie_name()}={cookie}".encode()}
    assert browser().get("/v1/desktop/status", headers=sent).status_code == 401
    assert browser().get("/v1/desktop/status", headers={entry.SERVER_HEADER: cookie.encode()}).status_code == 401
    assert browser().get(f"/enter/{cookie or 'x'}").status_code == 401


def test_the_mcp_server_gets_in_with_its_key_but_does_not_pass_for_the_agent():
    entry.guard(server_link.KEY)
    try:
        def ask(app_key):
            client = browser(WINDOW)
            to_app = httpx.MockTransport(lambda sent: httpx.Response(200, json={"code": client.request(
                sent.method, sent.url.path, content=sent.content, headers=dict(sent.headers)).status_code}))
            asking = upstream.AppClient(WINDOW, 5, transport=to_app, app_key=app_key)
            return asking.call("GET", "/v1/student-requests")["code"], asking.call("POST", "/v1/mcp/server/drafts", body={})
        assert ask(None)[0] == 401
        code, draft = ask(server_link.KEY)
        assert code == 200 and draft != {"code": 401}
        client = browser(WINDOW, headers={entry.SERVER_HEADER: server_link.KEY})
        refused = client.post("/v1/mcp/server/drafts", json={"jsonrpc": "2.0", "id": 1, "method": "tools/call",
                                                            "params": {"name": "draft_calendar_change", "arguments": {}}})
        assert "error" in refused.json()  # X-BK-Agent-Key is what says «the app's own agent»
    finally:
        entry.unguard()
    assert upstream.SERVER_HEADER == entry.SERVER_HEADER != server_link.HEADER


def test_the_shell_sends_both_sides_through_the_door(guarded):
    opener = Mock()
    assert bridge.DesktopApi(opener=opener, web_url=lambda: BROWSER).open_web("/settings/app") is True
    opened = opener.call_args.args[0]
    assert opened.startswith(f"{BROWSER}/enter/") and entry._state["window"] not in opened
    assert browser().get(opened).headers["location"] == "/settings/app"

    window = Mock()
    shell.boot(window, Mock(wait_ready=lambda: True))
    assert browser(WINDOW).get(window.load_url.call_args.args[0]).headers["location"] == shell.START_PAGE

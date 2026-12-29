"""BK-Agent desktop shell (docs/desktop_agent_plan.md, bước 1): OAuth handoff to the system browser, the page bridge,
single instance, the port rule, the background server and the shortcuts. No window is opened here."""
from __future__ import annotations

import json
import logging
import socket
import sys
import uuid
from contextlib import asynccontextmanager
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlparse

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from app.core import address
from app.core.oauth import handoff as oauth_handoff
from app.skill_runtime.connections import google_calendar as google
from desktop import bridge, shell, shortcuts, single_instance
from desktop.single_instance import SingleInstance

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows API")


@pytest.fixture(autouse=True)
def clean_handoffs():
    oauth_handoff.tickets.clear()
    yield
    oauth_handoff.tickets.clear()


def handoff_client() -> TestClient:
    app = FastAPI()
    app.include_router(oauth_handoff.router)
    return TestClient(app, base_url="http://127.0.0.1:8000")


# --- OAuth handoff -------------------------------------------------------------------------------------------------

def test_handoff_gives_the_system_browser_the_state_cookie_once():
    path = oauth_handoff.offer("st-1", cookie="google_oauth_state", cookie_path="/v1/google",
                               provider_url="https://accounts.google.com/o/oauth2/auth?state=st-1",
                               query_key="google", return_to="/connections")
    assert path.startswith("/v1/desktop/oauth/") and len(path.rsplit("/", 1)[1]) >= 40
    with handoff_client() as browser:
        first = browser.get(path, follow_redirects=False)
        assert first.status_code == 303
        assert first.headers["location"] == "https://accounts.google.com/o/oauth2/auth?state=st-1"
        cookie = first.headers["set-cookie"]
        assert cookie.startswith("google_oauth_state=st-1;")
        assert "Path=/v1/google" in cookie and "HttpOnly" in cookie and "SameSite=lax" in cookie
        assert browser.get(path, follow_redirects=False).status_code == 400  # one-time
        assert browser.get("/v1/desktop/oauth/unknown", follow_redirects=False).status_code == 400


def test_handoff_link_only_on_the_oauth_host():
    path = oauth_handoff.offer("st-2", cookie="c", cookie_path="/p", provider_url="https://example.test/",
                               query_key="mail", return_to="/")
    app = FastAPI()
    app.include_router(oauth_handoff.router)
    with TestClient(app, base_url="http://localhost:8000") as other:
        assert other.get(path, follow_redirects=False).status_code == 409
    assert oauth_handoff.tickets[path.rsplit("/", 1)[1]].opened is False


def test_finish_only_for_flows_that_went_through_the_browser():
    path = oauth_handoff.offer("st-3", cookie="c", cookie_path="/p", provider_url="https://example.test/",
                               query_key="mail", return_to="/")
    ticket = path.rsplit("/", 1)[1]
    assert oauth_handoff.finish("st-3", "connected") is None  # never opened: an ordinary browser flow
    with handoff_client() as client:
        assert client.get(f"{path}/result").json() == {"done": False}
        client.get(path, follow_redirects=False)
        page = oauth_handoff.finish("st-3", "weird")
        assert page is not None and "Quay lại cửa sổ BK-Agent" in page.body.decode()
        assert client.get(f"{path}/result").json() == {"done": True, "result": "failed", "next": "/?mail=failed"}
        assert ticket not in oauth_handoff.tickets
        assert client.get(f"{path}/result").status_code == 404


def test_handoffs_expire_and_are_bounded():
    for index in range(oauth_handoff.LIMIT):
        oauth_handoff.offer(f"s{index}", cookie="c", cookie_path="/p", provider_url="https://x.test/", query_key="google",
                            return_to="/", now=0)
    with pytest.raises(Exception) as refused:
        oauth_handoff.offer("one-more", cookie="c", cookie_path="/p", provider_url="https://x.test/", query_key="google",
                            return_to="/", now=1)
    assert getattr(refused.value, "status_code", None) == 429
    oauth_handoff.offer("later", cookie="c", cookie_path="/p", provider_url="https://x.test/", query_key="google",
                        return_to="/", now=oauth_handoff.TTL + 1)
    assert len(oauth_handoff.tickets) == 1


def test_google_connect_in_the_window_finishes_in_the_system_browser(tmp_path):
    """The window starts the flow (its cookie jar gets the cookie); a cookie-less browser finishes it via the handoff."""
    client_file = tmp_path / "client.json"
    client_file.write_text(json.dumps({"web": {"client_id": "id.apps.googleusercontent.com", "client_secret": "s"}}),
                           encoding="utf-8")
    app = FastAPI()
    app.include_router(google.router)
    app.include_router(oauth_handoff.router)
    google.pending.clear()
    google.destinations.clear()
    with patch.object(google, "CLIENT_FILE", client_file), patch.object(google, "TOKEN_FILE", tmp_path / "t.bin"), \
            TestClient(app, base_url="http://127.0.0.1:8000") as window, \
            TestClient(app, base_url="http://127.0.0.1:8000") as browser:
        started = window.post("/v1/google/connect", json={"return_to": "/connections"}).json()
        state = parse_qs(urlparse(started["url"]).query)["state"][0]
        assert browser.get(f"/v1/google/callback?state={state}&code=x").status_code == 400  # no cookie yet

        opened = browser.get(started["handoff"], follow_redirects=False)
        assert opened.headers["location"] == started["url"]
        flow = Mock()
        flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow), patch.object(google, "save_credentials"):
            done = browser.get(f"/v1/google/callback?state={state}&code=one-time", follow_redirects=False)
        assert done.status_code == 200 and "Đã kết nối xong" in done.text and "one-time" not in done.text
        assert window.get(f"{started['handoff']}/result").json()["next"] == "/connections?google=connected"
    google.pending.clear()
    google.destinations.clear()


@pytest.mark.parametrize("origin", ["http://bk-agent.localhost", "http://bk-agent.localhost:8000"])
def test_google_connect_on_the_browser_address_goes_through_127_and_comes_back(origin, tmp_path):
    client_file = tmp_path / "client.json"
    client_file.write_text(json.dumps({"web": {"client_id": "id.apps.googleusercontent.com", "client_secret": "s"}}),
                           encoding="utf-8")
    app = FastAPI()
    app.include_router(google.router)
    app.include_router(oauth_handoff.router)
    with patch.object(google, "CLIENT_FILE", client_file), patch.object(google, "TOKEN_FILE", tmp_path / "t.bin"), \
            TestClient(app, base_url=origin) as tab:
        started = tab.post("/v1/google/connect", json={"return_to": "/connections"}, headers={"Origin": origin})
        assert "set-cookie" not in started.headers
        url = started.json()["url"]
        assert url.startswith("http://127.0.0.1:8000/v1/desktop/oauth/")
        provider = tab.get(url, follow_redirects=False).headers["location"]
        state = parse_qs(urlparse(provider).query)["state"][0]
        flow = Mock()
        flow.credentials.has_scopes.return_value = True
        with patch.object(google, "new_flow", return_value=flow), patch.object(google, "save_credentials"):
            done = tab.get(f"http://127.0.0.1:8000/v1/google/callback?state={state}&code=x", follow_redirects=False)
    assert done.status_code == 303 and done.headers["location"] == f"{origin}/connections?google=connected"
    assert not oauth_handoff.tickets


def test_mail_connect_offers_a_handoff_with_its_own_cookie():
    from app.skill_runtime.student_requests import mail_send

    provider = Mock(id="gmail")
    with patch.object(mail_send, "require_enabled"), patch.object(mail_send, "_provider", return_value=provider), \
            patch.object(mail_send.mail_providers, "begin", return_value=("https://accounts.google.com/x", "ms-1", "v")):
        app = FastAPI()
        app.include_router(mail_send.router)
        with TestClient(app, base_url="http://127.0.0.1:8000") as client:
            body = client.post("/mail/gmail/connect", json={"return_to": "/connections"}).json()
    item = oauth_handoff.tickets[body["handoff"].rsplit("/", 1)[1]]
    assert (item.state, item.cookie, item.cookie_path, item.query_key, item.return_to) == \
        ("ms-1", mail_send.STATE_COOKIE, mail_send.COOKIE_PATH, "mail", "/connections")
    mail_send.oauth_pending.clear()


# --- page bridge ---------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("url, allowed", [
    ("https://ctt.hust.edu.vn/DisplayWeb/x", True),
    ("http://127.0.0.1:8000/v1/desktop/oauth/abc", True),
    ("mailto:ctsv@hust.edu.vn?subject=%C4%90%C6%A1n", True),
    ("file:///C:/Windows/System32/calc.exe", False),
    ("C:\\Windows\\System32\\calc.exe", False),
    ("\\\\server\\share\\x.exe", False),
    ("javascript:alert(1)", False),
    ("ms-settings:", False),
    ("https:///nohost", False),
    ("https://a.test/\r\nx", False),
    (None, False),
])
def test_only_web_and_mail_links_leave_the_window(url, allowed):
    assert (bridge.external_target(url) is not None) is allowed
    opener = Mock()
    assert bridge.DesktopApi(opener=opener).open_external(url) is allowed
    assert opener.called is allowed


@pytest.mark.parametrize("name, expected", [
    ("ban-nhap-don.txt", "ban-nhap-don.txt"),
    ("..\\..\\Windows\\win.ini", "win.ini.txt"),
    ("../x/đơn xin.txt", "đơn xin.txt"),
    ('a<b>:"c".txt', "a_b___c_.txt"),
    ("CON.txt", "ban-nhap.txt"),
    ("lich-hoc.ics", "lich-hoc.ics"),
    ("lich-hoc.ics.exe", "lich-hoc.ics.exe.txt"),
    ("", "ban-nhap.txt"),
    (None, "ban-nhap.txt"),
])
def test_save_dialog_suggests_a_plain_text_name(name, expected):
    assert bridge.safe_filename(name) == expected


def test_save_text_writes_utf8_with_windows_line_ends(tmp_path):
    target = tmp_path / "out.txt"
    asked = []
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or str(target))
    assert api.save_text("../don.txt", "Kính gửi\r\nBan Đào tạo\n") == str(target)
    assert asked == ["don.txt"]
    assert target.read_bytes() == "Kính gửi\r\nBan Đào tạo\r\n".encode("utf-8")
    assert bridge.DesktopApi(ask_save_path=lambda name: None).save_text("x.txt", "y") == ""  # cancelled
    assert api.save_text("x.txt", "y" * (bridge.MAX_TEXT + 1)) == ""
    assert bridge.DesktopApi().save_text("x.txt", "y") == ""  # no window yet


def test_save_zip_writes_only_a_zip_under_a_zip_name(tmp_path):
    import base64

    target = tmp_path / "out.zip"
    asked = []
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or str(target))
    data = b"PK\x03\x04rest"
    assert api.save_zip("../wayfinding-0.2.0.zip", base64.b64encode(data).decode()) == str(target)
    assert asked == ["wayfinding-0.2.0.zip"] and target.read_bytes() == data
    assert bridge.safe_filename("x.exe", bridge.DEFAULT_ZIP, (".zip",)) == "x.exe.zip"
    assert api.save_zip("x.zip", base64.b64encode(b"MZ not a zip").decode()) == ""
    assert api.save_zip("x.zip", "not base64!") == ""
    assert bridge.DesktopApi().save_zip("x.zip", base64.b64encode(data).decode()) == ""  # no window yet


def test_bridge_exposes_only_the_page_methods():
    public = {name for name in dir(bridge.DesktopApi(ask_save_path=lambda n: None)) if not name.startswith("_")}
    assert public == {"after_failure", "open_external", "open_web", "pick_folder", "save_backup", "save_file", "save_text", "save_zip"}


def test_the_copy_of_the_data_goes_where_the_student_chose(tmp_path, monkeypatch):
    from app.core import backup, paths

    asked, written = [], []
    api = bridge.DesktopApi(ask_save_path=lambda name: asked.append(name) or str(tmp_path / "a.zip"))
    monkeypatch.setattr(backup, "write", lambda target: written.append(target))
    assert api.save_backup() == {"path": "", "error": ""} and not asked  # from the repo: the data folder is the repo
    monkeypatch.setattr(paths, "PACKAGED", True)
    assert api.save_backup() == {"path": str(tmp_path / "a.zip"), "error": ""} and written == [tmp_path / "a.zip"]
    assert asked[0].startswith("BK-Agent-") and asked[0].endswith(".zip")
    monkeypatch.setattr(backup, "write", Mock(side_effect=OSError("full")))
    assert "ổ đĩa đầy" in api.save_backup()["error"]
    assert bridge.DesktopApi(ask_save_path=lambda name: None).save_backup() == {"path": "", "error": ""}  # cancelled


# --- single instance, port, server ---------------------------------------------------------------------------------

@windows_only
def test_second_instance_does_not_get_the_mutex():
    name = f"Local\\BK-Agent.Test.{uuid.uuid4().hex}"
    first = SingleInstance(name)
    second = SingleInstance(name)
    try:
        assert first.acquired and not second.acquired
        first.release()
        third = SingleInstance(name)
        assert third.acquired
        third.release()
    finally:
        first.release()
        second.release()


@windows_only
def test_looking_for_a_running_app_takes_nothing():
    name = f"Local\\BK-Agent.Test.{uuid.uuid4().hex}"
    assert not single_instance.is_open(name)
    app = SingleInstance(name)
    try:
        assert app.acquired and single_instance.is_open(name)
    finally:
        app.release()
    assert not single_instance.is_open(name)


def test_one_running_app_per_data_folder(monkeypatch, tmp_path):
    """The repo's app keeps the names it always had; scripts/release/bk-agent.iss waits for the packaged app's."""
    monkeypatch.delenv("BK_AGENT_HOME", raising=False)
    monkeypatch.setattr(single_instance.paths, "PACKAGED", False)
    assert single_instance.mark() == ""
    monkeypatch.setattr(single_instance.paths, "PACKAGED", True)
    assert single_instance.mark() == ".App"
    monkeypatch.setenv("BK_AGENT_HOME", str(tmp_path))
    marks = set()
    for home in (tmp_path / "a", tmp_path / "b"):
        monkeypatch.setattr(single_instance.paths, "HOME", home)
        marks.add(single_instance.mark())
    assert len(marks) == 2 and not marks & {"", ".App"}


def test_from_the_repo_a_busy_port_is_said_and_never_replaced():
    assert address.app_url() == "http://127.0.0.1:8000"
    assert "8000" in shell.port_busy() and "không tự đổi cổng" in shell.port_busy()


def test_backend_starts_in_a_thread_and_stops_through_the_lifespan():
    events = []

    @asynccontextmanager
    async def lifespan(_app):
        events.append("start")
        yield
        events.append("stop")  # app/main.py stops the background loop here

    app = FastAPI(lifespan=lifespan)
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    backend = shell.Backend(app, port=port)
    backend.start()
    assert backend.wait_ready(timeout=20)
    backend.stop(timeout=20)
    assert not backend.thread.is_alive()
    assert events == ["start", "stop"] and backend.error is None


def free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


def test_backend_also_serves_the_browser_address_and_frees_both_ports():
    import httpx

    app = FastAPI()
    app.get("/ping")(lambda: "ok")
    port, web_port = free_port(), free_port()
    backend = shell.Backend(app, port=port, web_port=web_port)
    backend.start()
    assert backend.wait_ready(timeout=20) and backend.on_web_port
    for number in (port, web_port):
        assert httpx.get(f"http://127.0.0.1:{number}/ping", trust_env=False).json() == "ok"
    assert backend.web_url() == f"http://bk-agent.localhost:{web_port}"
    backend.stop(timeout=20)
    assert address.port_free(port) and address.port_free(web_port)


def test_a_taken_web_port_leaves_the_app_running_on_its_own():
    with socket.socket() as taken:
        taken.bind(("127.0.0.1", 0))
        taken.listen()
        backend = shell.Backend(FastAPI(), port=free_port(), web_port=taken.getsockname()[1])
        backend.start()
        assert backend.wait_ready(timeout=20) and not backend.on_web_port
        assert backend.web_url() == f"http://bk-agent.localhost:{backend.port}"
        backend.stop(timeout=20)


def test_the_browser_address_has_no_port_on_80_and_matches_the_guard():
    from app.core import http_guard

    backend = shell.Backend(FastAPI(), web_port=shell.WEB_PORT)
    assert backend.web_url() == "http://bk-agent.localhost:8000"
    backend.on_web_port = True
    assert backend.web_url() == "http://bk-agent.localhost" and shell.WEB_HOST == http_guard.WEB_HOST


def test_open_web_only_opens_pages_of_this_app():
    opener = Mock()
    api = bridge.DesktopApi(opener=opener, web_url=lambda: "http://bk-agent.localhost")
    assert api.open_web("/settings/personal?theme=dark") is True
    opener.assert_called_once_with("http://bk-agent.localhost/settings/personal?theme=dark")
    for path in ("//evil.example", ".evil.example/", "@evil.example/", "https://evil.example", None):
        assert api.open_web(path) is False
    assert opener.call_count == 1


def test_backend_reports_a_failed_start():
    backend = shell.Backend("app.no_such_module:app", port=0)
    backend.start()
    assert backend.wait_ready(timeout=20) is False
    backend.thread.join(5)
    assert backend.error is not None


def test_splash_is_the_logo_only_and_the_window_opens_a_new_chat():
    page = shell.splash_page()
    assert "class='logo'" in page and "@keyframes" in page
    assert "Lần đầu" not in page and "<h2>" not in page  # no visible text, only the screen-reader status
    assert shell.START_PAGE == "/?new=1"


@pytest.mark.parametrize("starts", [True, False])
def test_the_page_shows_even_when_webview2_comes_up_after_it(starts):
    """pywebview's on_webview_ready loads ``real_url``, else ``html``: it must not put the logo back over the page."""
    shown = []
    window = SimpleNamespace(real_url=None, html=shell.splash_page(), load_url=shown.append, load_html=shown.append)
    readied = []
    shell.boot(window, SimpleNamespace(start=lambda: None, wait_ready=lambda: starts), lambda: readied.append(True))
    assert shown == [window.real_url or window.html] and readied == ([] if starts else [True])
    assert (window.real_url or "").endswith(shell.START_PAGE) if starts else "chưa khởi động được" in window.html


def test_logging_without_console(tmp_path):
    from run_local import configure_logging

    root = logging.getLogger()
    saved = root.handlers[:], root.level
    try:
        configure_logging(tmp_path, console=False)
        kinds = [type(handler).__name__ for handler in root.handlers]
        assert kinds == ["RotatingFileHandler"]
    finally:
        for handler in root.handlers:
            handler.close()
        root.handlers[:], _ = saved
        root.setLevel(saved[1])


# --- shortcuts -----------------------------------------------------------------------------------------------------

def test_shortcuts_run_the_pythonw_beside_the_running_python(tmp_path, monkeypatch):
    monkeypatch.setattr("sys.executable", str(tmp_path / "python" / "python.exe"))  # the packaged app's own Python
    root = tmp_path / "BK-Agent"
    items = shortcuts.plan(root, [tmp_path / "Desktop" / "BK-Agent.lnk", tmp_path / "Programs" / "BK-Agent.lnk"])
    assert [item.path.name for item in items] == ["BK-Agent.lnk", "BK-Agent.lnk"]
    for item in items:
        assert item.target == tmp_path / "python" / "pythonw.exe"
        assert item.arguments == f'-X utf8 "{root / "bk_agent.py"}"'
        assert item.working_dir == root
        assert item.icon.name == "bk-agent.ico" and item.icon.is_file()


def test_shortcut_script_quotes_every_path():
    item = shortcuts.Shortcut(Path("C:/Users/O'Neil/Desktop/BK-Agent.lnk"), Path("C:/$x/pythonw.exe"), '-X utf8 "a b"',
                              Path("C:/a b"), Path("C:/i.ico"))
    script = shortcuts.powershell_script(item)
    assert "'C:\\Users\\O''Neil\\Desktop\\BK-Agent.lnk'" in script or "'C:/Users/O''Neil/Desktop/BK-Agent.lnk'" in script
    assert "'-X utf8 \"a b\"'" in script
    assert "$link.Save()" in script and "\"$x" not in script


def test_launcher_exists_and_delegates_to_the_shell():
    text = (shell.PROGRAM / "bk_agent.py").read_text(encoding="utf-8")
    assert "from desktop.shell import main" in text

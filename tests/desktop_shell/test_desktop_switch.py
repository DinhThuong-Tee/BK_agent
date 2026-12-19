"""«Mở trong app» / «Mở trên web» (owner, 2026-12-18): a browser tab asks the desktop window to show the same page.
No window is opened: the window is a Mock and the shell's listener is a plain function."""
from __future__ import annotations

from pathlib import Path
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from app.core import desktop_events
from app.main import app
from desktop.tray import Controller

PAGE = {"Origin": "http://127.0.0.1:8000", "Sec-Fetch-Site": "same-origin"}


@pytest.fixture
def window_listening():
    shown: list[str] = []
    desktop_events.subscribe_pages(shown.append)
    try:
        yield shown
    finally:
        desktop_events.unsubscribe_pages(shown.append)


@pytest.mark.parametrize("path", ["/", "/?session_id=abc&theme=dark&text=large", "/settings/personal", "/projects/p1"])
def test_pages_of_the_app_are_accepted(path):
    assert desktop_events.safe_page_path(path) == path


@pytest.mark.parametrize("path", [
    "", "settings", "//evil.example/x", "/\\evil.example", "http://evil.example/", "javascript:alert(1)",
    "/a\nb", "/a\x00", "/" + "a" * desktop_events.MAX_PATH, None, 42,
])
def test_anything_else_is_refused(path):
    assert desktop_events.safe_page_path(path) is None
    assert desktop_events.show_page(path) is False


def test_status_says_whether_a_window_listens(window_listening):
    client = TestClient(app)
    assert client.get("/v1/desktop/status").json() == {"in_app": True}
    desktop_events.unsubscribe_pages(window_listening.append)
    assert client.get("/v1/desktop/status").json() == {"in_app": False}


def test_show_passes_the_path_to_the_window(window_listening):
    response = TestClient(app).post("/v1/desktop/show", json={"path": "/?session_id=s1&theme=dark"}, headers=PAGE)
    assert response.status_code == 200 and response.json() == {"shown": True}
    assert window_listening == ["/?session_id=s1&theme=dark"]


def test_show_without_the_app_says_so():
    response = TestClient(app).post("/v1/desktop/show", json={"path": "/"}, headers=PAGE)
    assert response.status_code == 409


def test_show_refuses_another_site_and_a_bad_path(window_listening):
    client = TestClient(app)
    other = {"Origin": "http://evil.example", "Sec-Fetch-Site": "cross-site"}
    assert client.post("/v1/desktop/show", json={"path": "/"}, headers=other).status_code == 403
    assert client.post("/v1/desktop/show", json={"path": "/"}).status_code == 403  # no Origin: not a click on the page
    assert client.post("/v1/desktop/show", json={"path": "//evil.example"}, headers=PAGE).status_code == 422
    assert window_listening == []


def test_a_failing_window_does_not_break_the_server():
    def broken(_path: str) -> None:
        raise RuntimeError("window gone")
    desktop_events.subscribe_pages(broken)
    try:
        assert desktop_events.show_page("/") is False
        response = TestClient(app).post("/v1/desktop/show", json={"path": "/"}, headers=PAGE)
        assert response.status_code == 503
    finally:
        desktop_events.unsubscribe_pages(broken)


def test_the_window_loads_the_page_then_comes_forward(tmp_path: Path):
    window, forward = Mock(), Mock()
    ctl = Controller(window, notify=Mock(), foreground=lambda: False, bring_forward=forward,
                     state_file=tmp_path / "state.json", reminders_paused=lambda: False, pause_reminders=Mock(),
                     autostart_enabled=lambda: False, set_autostart=Mock(), app_url="http://127.0.0.1:8000/")
    ctl.show_page("/settings/personal?theme=dark")
    window.load_url.assert_called_once_with("http://127.0.0.1:8000/settings/personal?theme=dark")
    window.show.assert_called_once()
    forward.assert_called_once()

"""BK-Agent bước 2: tray, hide on close, pause reminders, start with Windows, notifications. No window or tray icon
is opened here; the Windows registry tests use a throwaway key under HKCU\\Software."""
from __future__ import annotations

import json
import sys
import threading
import time
import uuid
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

import pytest
from fastapi.testclient import TestClient

from app.core import desktop_events
from app.core.chat import api as chat_api
from app.core.desktop_events import TurnDone
from desktop import autostart, shell, webview2
from desktop.single_instance import Signal, SingleInstance, quit_running, signal_running
from desktop.tray import ANSWERED, APPROVAL, TRAY_HINT, Controller, notification_for

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows API")


def controller(tmp_path: Path, **overrides) -> tuple[Controller, Mock]:
    window = Mock()
    state = {"autostart": False}
    parts = dict(
        notify=Mock(), foreground=lambda: False, bring_forward=Mock(), state_file=tmp_path / "desktop-state.json",
        autostart_enabled=lambda: state["autostart"], set_autostart=lambda value: state.update(autostart=value),
        app_url="http://127.0.0.1:8000/")
    parts.update(overrides)
    return Controller(window, **parts), window


# --- closing hides; Thoát hẳn quits --------------------------------------------------------------------------------

def test_closing_hides_to_the_tray_and_explains_once(tmp_path):
    ctl, window = controller(tmp_path)
    assert ctl.on_closing() is False  # pywebview keeps the window
    for _ in range(50):
        if window.hide.called:
            break
        time.sleep(0.01)
    window.hide.assert_called_once()
    ctl.notify.assert_called_once_with(TRAY_HINT)
    assert json.loads((tmp_path / "desktop-state.json").read_text(encoding="utf-8")) == {"tray_hint_shown": True}
    assert ctl.on_closing() is False
    ctl.notify.assert_called_once()  # the hint is shown only the first time, also after a restart

    ctl.quit()
    window.destroy.assert_called_once()
    assert ctl.on_closing() is True


@pytest.mark.parametrize("how, then", [("leave", "update"), ("quit", ""), ("reopen", "open")])
def test_what_follows_depends_on_who_closed_the_app(tmp_path, how, then):
    """A waiting version is installed after «Thoát hẳn», not when the installer itself or the page «Ứng dụng» closes the app."""
    ctl, window = controller(tmp_path)
    getattr(ctl, how)()
    window.destroy.assert_called_once()
    assert ctl.on_closing() is True and ctl.then == then


def test_the_tray_item_is_the_one_that_may_install(tmp_path):
    ctl, _ = controller(tmp_path)
    leave = next(item for item in shell_icon(ctl).menu.items if item.text == "Thoát hẳn")
    leave(None)
    assert ctl.then == "update"


def test_open_shows_maximizes_and_brings_forward(tmp_path):
    ctl, window = controller(tmp_path)
    ctl.open()
    window.show.assert_called_once()
    window.maximize.assert_called_once()
    ctl.bring_forward.assert_called_once()


def test_menu_toggles(tmp_path):
    ctl, _ = controller(tmp_path)
    ctl.toggle_autostart()
    assert ctl.autostart_enabled() is True


def test_autostart_failure_is_told_not_raised(tmp_path):
    ctl, _ = controller(tmp_path, set_autostart=Mock(side_effect=PermissionError("denied")))
    ctl.toggle_autostart()
    ctl.notify.assert_called_once_with("Không đổi được cài đặt chạy cùng Windows.")


def test_tray_menu_has_the_planned_items(tmp_path):
    ctl, _ = controller(tmp_path)
    icon = shell_icon(ctl)
    labels = [item.text for item in icon.menu.items if item.text and not item.text.startswith("- ")]  # no separators
    assert labels == ["Mở BK-Agent", "Chạy cùng Windows", "Thoát hẳn"]
    assert icon.menu.items[0].default


def shell_icon(ctl):
    from desktop.tray import build_icon

    return build_icon(ctl, shell.ICON)


# --- notifications -------------------------------------------------------------------------------------------------

@pytest.mark.parametrize("event, foreground, expected", [
    (TurnDone(2, True), False, APPROVAL),
    (TurnDone(40, False), False, ANSWERED),
    (TurnDone(3, False), False, None),
    (TurnDone(40, True), True, None),  # the student is looking at the window
])
def test_notification_policy(event, foreground, expected):
    assert notification_for(event, foreground) == expected


def test_notifications_never_carry_the_conversation():
    for text in (APPROVAL, ANSWERED, TRAY_HINT):
        assert "{" not in text and len(text) < 200


def test_chat_stream_reports_the_turn_without_its_text():
    seen: list[TurnDone] = []
    desktop_events.subscribe(seen.append)
    draft = SimpleNamespace(model_dump=lambda: {
        "answer": "Bí mật của sinh viên", "citations": [], "status": "ok", "generated_by": "test",
        "retrieval": {"linear": True, "graph": False, "selected_mode": "auto", "selection_reason": "t"},
        "actions": [{"type": "confirm_draft", "label": "Xác nhận", "payload_hash": "h", "task_id": "t",
                     "request_id": "r", "summary": "s"}]})
    try:
        from app.main import app

        with patch.object(chat_api, "chat", lambda request, http_request: draft), \
                patch.object(chat_api.ChatResponseOut, "model_validate",
                             lambda value: SimpleNamespace(model_dump=lambda mode=None: value)):
            response = TestClient(app).post("/v1/chat/stream", json={"question": "Đặt lịch học"})
        assert response.status_code == 200
    finally:
        desktop_events.unsubscribe(seen.append)
    assert len(seen) == 1 and seen[0].needs_approval is True and seen[0].seconds >= 0
    assert "Bí mật" not in repr(seen[0])


def test_a_broken_listener_never_breaks_the_turn():
    def broken(event):
        raise RuntimeError("tray gone")

    desktop_events.subscribe(broken)
    try:
        desktop_events.turn_done(1.0, [{"type": "builtin_skill"}])  # no exception
    finally:
        desktop_events.unsubscribe(broken)
    assert desktop_events.needs_approval([{"type": "pending_draft"}]) is False
    assert all(desktop_events.needs_approval([{"type": kind}]) for kind in ("confirm_draft", "mcp_call", "file_changes"))


# --- pause reminders -----------------------------------------------------------------------------------------------

# --- start with Windows --------------------------------------------------------------------------------------------

@pytest.mark.parametrize("python", ["python.exe", "pythonw.exe"])
def test_autostart_command_starts_this_copy_in_the_tray(tmp_path, monkeypatch, python):
    """With the pythonw.exe beside the Python running now: the repo's .venv or the packaged app's own."""
    monkeypatch.setattr("sys.executable", str(tmp_path / "Scripts" / python))
    assert autostart.command(tmp_path) == (f'"{tmp_path / "Scripts" / "pythonw.exe"}" -X utf8 '
                                           f'"{tmp_path / "bk_agent.py"}" --tray')


def test_autostart_stays_on_when_the_drive_is_written_in_another_case(monkeypatch):
    monkeypatch.setattr(autostart, "current", lambda key, name: autostart.command().swapcase())
    assert autostart.enabled() is True


@windows_only
def test_autostart_registry_round_trip():
    import winreg

    key = rf"Software\BK-Agent-Tests\{uuid.uuid4().hex}"
    try:
        assert autostart.enabled(key) is False
        autostart.set_enabled(True, key)
        assert autostart.current(key) == autostart.command() and autostart.enabled(key)
        autostart.set_enabled(True, key, root=Path("C:/elsewhere"))
        assert autostart.enabled(key) is False  # a value for another copy is not ours
        autostart.set_enabled(False, key)
        autostart.set_enabled(False, key)  # already off: no error
        assert autostart.current(key) is None
    finally:
        for path in (key, r"Software\BK-Agent-Tests"):
            try:
                winreg.DeleteKey(winreg.HKEY_CURRENT_USER, path)
            except OSError:
                pass


def test_tray_and_quit_flags():
    assert shell.parse_args(["--tray"]).tray is True
    assert (shell.parse_args([]).tray, shell.parse_args([]).quit, shell.parse_args(["--quit"]).quit) == (False, False, True)


# --- second launch shows the hidden window -------------------------------------------------------------------------

@windows_only
def test_second_launch_signals_the_running_app():
    name = f"Local\\BK-Agent.Test.{uuid.uuid4().hex}"
    assert signal_running(name) is False  # nobody listens
    signal = Signal(name)
    shown = threading.Event()
    try:
        signal.listen(shown.set, poll_ms=50)
        assert signal_running(name) is True
        assert shown.wait(5)
    finally:
        signal.close()


@windows_only
def test_the_installer_asks_the_running_app_to_quit_and_waits():
    mutex, event = (f"Local\\BK-Agent.Test.{uuid.uuid4().hex}" for _ in range(2))
    assert quit_running(0, mutex, event) is True  # none is open
    app = SingleInstance(mutex)
    assert quit_running(0.1, mutex, event) is False  # open, and does not answer
    signal = Signal(event)
    try:
        signal.listen(app.release, poll_ms=50)
        assert quit_running(10, mutex, event) is True
        assert app.handle is None
    finally:
        signal.close()


# --- Microsoft Edge WebView2 -----------------------------------------------------------------------------------------

@pytest.fixture
def no_webview2(monkeypatch, tmp_path):
    """A computer without it: ``ran`` is what was started, and afterwards it is there or not (``works``)."""
    state = SimpleNamespace(there=False, works=True, ran=[])
    monkeypatch.setattr(webview2, "found", lambda: state.there)
    monkeypatch.setattr(webview2, "INSTALLER", tmp_path / "setup.exe")
    monkeypatch.setattr(webview2.subprocess, "run", lambda command, **options: (state.ran.append(command), setattr(state, "there", state.works)))
    return state


def test_a_missing_webview2_is_installed_when_the_user_agrees(no_webview2):
    tell, ask = Mock(), Mock(return_value=True)
    webview2.INSTALLER.touch()
    assert webview2.ready(tell, ask) is True
    assert no_webview2.ran == [[str(webview2.INSTALLER), "/install"]] and not tell.called
    assert webview2.ready(tell, ask) is True and ask.call_count == 1  # there now: nothing is asked


def test_without_a_webview2_the_app_says_why_it_does_not_open(no_webview2):
    tell = Mock()
    assert webview2.ready(tell, Mock()) is False  # from the repo: no installer beside the code
    assert webview2.PAGE in tell.call_args.args[0]
    webview2.INSTALLER.touch()
    assert webview2.ready(tell, Mock(return_value=False)) is False and no_webview2.ran == []  # Cancel
    no_webview2.works = False
    assert webview2.ready(tell, Mock(return_value=True)) is False
    assert "Kiểm tra mạng" in tell.call_args.args[0]


@windows_only
def test_webview2_is_looked_for_where_the_window_library_does():
    import inspect

    import webview

    source = (Path(inspect.getfile(webview)).parent / "platforms" / "winforms.py").read_text(encoding="utf-8")
    assert webview2.CLIENT.rsplit("\\", 1)[1] in source and r"WOW6432Node\Microsoft\EdgeUpdate\Clients" in source

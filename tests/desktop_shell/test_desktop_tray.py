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
from desktop import autostart, shell
from desktop.single_instance import ShowSignal, signal_running
from desktop.tray import ANSWERED, APPROVAL, TRAY_HINT, Controller, notification_for

windows_only = pytest.mark.skipif(sys.platform != "win32", reason="Windows API")


def controller(tmp_path: Path, **overrides) -> tuple[Controller, Mock]:
    window = Mock()
    state = {"paused": False, "autostart": False}
    parts = dict(
        notify=Mock(), foreground=lambda: False, bring_forward=Mock(), state_file=tmp_path / "desktop-state.json",
        reminders_paused=lambda: state["paused"], pause_reminders=lambda value: state.update(paused=value),
        autostart_enabled=lambda: state["autostart"], set_autostart=lambda value: state.update(autostart=value))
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


def test_open_shows_maximizes_and_brings_forward(tmp_path):
    ctl, window = controller(tmp_path)
    ctl.open()
    window.show.assert_called_once()
    window.maximize.assert_called_once()
    ctl.bring_forward.assert_called_once()


def test_menu_toggles(tmp_path):
    ctl, _ = controller(tmp_path)
    ctl.toggle_reminders()
    assert ctl.reminders_paused() is True
    ctl.toggle_reminders()
    assert ctl.reminders_paused() is False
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
    assert labels == ["Mở BK-Agent", "Tạm dừng nhắc lịch", "Chạy cùng Windows", "Thoát hẳn"]
    assert icon.menu.items[0].default
    paused = next(item for item in icon.menu.items if item.text == "Tạm dừng nhắc lịch")
    assert paused.checked is False
    ctl.toggle_reminders()
    assert paused.checked is True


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


# --- pause reminders -----------------------------------------------------------------------------------------------

def test_paused_reminders_send_nothing():
    from app.skill_runtime.personal_calendar import telegram_calendar

    with patch.object(telegram_calendar, "tick") as tick:
        telegram_calendar.pause_reminders(True)
        try:
            telegram_calendar.step()
            tick.assert_not_called()
        finally:
            telegram_calendar.pause_reminders(False)
        telegram_calendar.step()
        tick.assert_called_once()


# --- start with Windows --------------------------------------------------------------------------------------------

def test_autostart_command_starts_this_copy_in_the_tray(tmp_path):
    assert autostart.command(tmp_path) == (f'"{tmp_path / ".venv" / "Scripts" / "pythonw.exe"}" -X utf8 '
                                           f'"{tmp_path / "bk_agent.py"}" --tray')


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


def test_tray_flag():
    assert shell.parse_args(["--tray"]).tray is True
    assert shell.parse_args([]).tray is False


# --- second launch shows the hidden window -------------------------------------------------------------------------

@windows_only
def test_second_launch_signals_the_running_app():
    name = f"Local\\BK-Agent.Test.{uuid.uuid4().hex}"
    assert signal_running(name) is False  # nobody listens
    signal = ShowSignal(name)
    shown = threading.Event()
    try:
        signal.listen(shown.set, poll_ms=50)
        assert signal_running(name) is True
        assert shown.wait(5)
    finally:
        signal.close()

"""A new version installed while the app sits in the tray (desktop/quiet_update.py): when it may, and what keeps the app open.
No window and no installer here."""
from types import SimpleNamespace
from unittest.mock import Mock

import pytest

from app.core import desktop_events, entry, idle
from app.core.chat import api as chat_api
from app.core.updates import service
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.student_qa.school_updates import service as school_updates
from desktop import quiet_update
from desktop.quiet_update import HIDDEN_FOR, QuietUpdate
from desktop.tray import DRAFT_WAITS, Controller


@pytest.fixture
def app(tmp_path, monkeypatch):
    """The app in the tray for long enough, with a version that has arrived. ``clock[0]`` is the time."""
    clock = [10_000.0]
    monkeypatch.setattr("time.monotonic", lambda: clock[0])
    monkeypatch.setattr("time.sleep", lambda seconds: clock.__setitem__(0, clock[0] + seconds))
    window = Mock()
    window.evaluate_js.return_value = False
    controller = Controller(window, notify=Mock(), foreground=lambda: False, bring_forward=Mock(), state_file=tmp_path / "state.json",
                            autostart_enabled=lambda: False, set_autostart=Mock(), hidden=True)
    found = SimpleNamespace(clock=clock, window=window, controller=controller, quiet=QuietUpdate(controller, window), install=Mock(), offered=True, unseen=True)
    monkeypatch.setattr(service, "install", found.install)
    monkeypatch.setattr(service, "may_install_unseen", lambda: found.offered)
    monkeypatch.setattr(service, "installing_unseen", lambda: found.unseen)
    monkeypatch.setattr(idle, "busy", lambda: None)
    clock[0] += HIDDEN_FOR
    return found


def test_it_installs_after_a_while_in_the_tray(app):
    app.clock[0] -= 1
    app.quiet.run_due()
    assert not app.install.called
    app.clock[0] += 1
    app.quiet.run_due()
    app.install.assert_called_once_with(unseen=True)


def test_an_open_window_is_left_alone_and_closing_it_starts_the_wait_again(app):
    app.controller.open()
    app.quiet.run_due()
    app.controller.on_closing()
    app.quiet.run_due()
    assert not app.install.called
    app.clock[0] += HIDDEN_FOR
    app.quiet.run_due()
    assert app.install.called


def test_without_a_version_nobody_asks_the_page(app):
    app.offered = False
    app.quiet.run_due()
    assert not app.install.called and not app.window.evaluate_js.called


def test_what_is_in_hand_comes_first(app, monkeypatch):
    monkeypatch.setattr(idle, "busy", lambda: "a download")
    app.quiet.run_due()
    monkeypatch.setattr(idle, "busy", lambda: None)
    app.window.evaluate_js.return_value = True  # text not sent
    app.quiet.run_due()
    app.window.evaluate_js.side_effect = RuntimeError("closing")
    app.quiet.run_due()
    assert not app.install.called


def test_an_answer_that_came_in_the_tray_waits_to_be_read(app):
    app.controller.on_turn(desktop_events.TurnDone(40, False))
    app.clock[0] += 10 * HIDDEN_FOR
    app.quiet.run_due()
    assert not app.install.called
    app.controller.open()
    app.controller.on_closing()
    app.clock[0] += HIDDEN_FOR
    app.quiet.run_due()
    assert app.install.called


def test_a_draft_shown_before_the_window_was_closed_may_still_be_approved(app):
    app.controller.open()
    app.controller.on_turn(desktop_events.TurnDone(2, True))
    app.controller.on_closing()
    app.clock[0] += DRAFT_WAITS - 1
    app.quiet.run_due()
    assert not app.install.called
    app.clock[0] += 1
    app.quiet.run_due()
    assert app.install.called


def test_a_draft_waits_no_longer_than_it_is_valid():
    from app.agent.confirmations import DRAFT_TTL

    assert DRAFT_WAITS >= DRAFT_TTL.total_seconds()


def test_a_student_who_came_back_meanwhile_keeps_the_app(app):
    app.controller.open()
    app.quiet.asked_to_quit()
    assert not app.window.destroy.called


def test_the_app_closes_for_the_installer_once_a_short_request_has_ended(app, monkeypatch):
    waits = iter(["a request", "a request", None])
    monkeypatch.setattr(idle, "busy", lambda: next(waits))
    app.quiet.asked_to_quit()
    assert app.window.destroy.called and app.controller.then == ""
    app.window.destroy.reset_mock()
    monkeypatch.setattr(idle, "busy", lambda: "a request")
    app.quiet.asked_to_quit()
    assert not app.window.destroy.called


def test_an_installer_the_student_started_is_not_kept_waiting(app, monkeypatch):
    app.unseen = False
    app.controller.open()
    monkeypatch.setattr(idle, "busy", lambda: "a request")
    app.quiet.asked_to_quit()
    assert app.window.destroy.called


def test_a_page_that_never_answers_counts_as_unsaved(app, monkeypatch):
    import threading

    never = threading.Event()
    monkeypatch.setattr(quiet_update, "PAGE_ANSWERS", 0.05)
    app.window.evaluate_js.side_effect = lambda script: never.wait(5)
    app.quiet.run_due()
    never.set()
    assert not app.install.called


# --- app/core/idle.py -------------------------------------------------------------------------------------------------

def test_the_app_is_idle_until_it_has_something_in_hand(monkeypatch):
    assert idle.busy() is None
    with monkeypatch.context() as patch:
        patch.setitem(chat_api.RUNNING, "r", object())
        assert idle.busy() == "an answer"
    with monkeypatch.context() as patch:
        patch.setitem(school_updates.jobs, "u", {"state": "reading"})
        assert idle.busy() == "documents to add"
        patch.setitem(school_updates.jobs, "u", {"state": "failed"})
        assert idle.busy() is None
    with monkeypatch.context() as patch:
        patch.setattr(task_registration.portal, "context", object())
        assert idle.busy() == "a page of the school"
        patch.setattr(task_registration.portal, "context_closed", True)
        assert idle.busy() is None


def test_a_request_counts_until_its_answer_has_ended():
    import asyncio

    seen = []

    async def inner(scope, receive, send):
        seen.append((entry.in_flight(), idle.busy()))
        raise RuntimeError("cut")

    door = entry.Door(inner)
    with pytest.raises(RuntimeError):
        asyncio.run(door({"type": "http", "method": "GET", "path": "/health", "headers": []}, None, None))
    assert seen == [(1, "a request")] and entry.in_flight() == 0

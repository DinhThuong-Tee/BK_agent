"""From bk_agent.py to the end of the process: the count of failed openings, and what follows once the app is closed
(app/core/updates/opening.py, desktop/shell.py main). Nothing of Windows is opened here."""
import sys

import pytest

import bk_agent
from app.core.updates import opening, service
from desktop import shell, single_instance


class Instance:
    acquired = True

    def __init__(self, log):
        self.log = log

    def release(self):
        self.log.append("released")


@pytest.fixture
def ran(monkeypatch):
    """What happened, in order. The app itself is ``ran.app``: what it returns, or raises."""
    log = type("Log", (list,), {"app": (0, "")})()

    def app(*_):
        log.append("app")
        if isinstance(log.app, Exception):
            raise log.app
        return log.app
    monkeypatch.setattr(sys, "argv", ["bk_agent.py"])
    monkeypatch.setattr(shell, "_run", app)
    monkeypatch.setattr(shell, "set_app_id", lambda: None)
    monkeypatch.setattr(shell, "open_again", lambda: log.append("open again"))
    monkeypatch.setattr(service, "install_when_quitting", lambda: log.append("install"))
    monkeypatch.setattr(opening, "begin", lambda ask: log.append("counted") or False)
    monkeypatch.setattr(opening, "opened", lambda: log.append("opened"))
    monkeypatch.setattr(single_instance, "is_open", lambda: False)
    monkeypatch.setattr(single_instance, "SingleInstance", lambda *_: Instance(log))
    monkeypatch.setattr(single_instance, "Signal", lambda name: type("Signal", (), {"close": lambda self: None})())
    monkeypatch.setattr(single_instance, "quit_running", lambda: True)
    monkeypatch.setattr(single_instance, "signal_running", lambda: log.append("showed the other one") or True)
    return log


def test_an_app_that_was_open_ends_the_count(ran):
    assert bk_agent.run() == 0
    assert ran == ["counted", "app", "released", "opened"]


@pytest.mark.parametrize("then, last", [("open", "open again"), ("update", "install")])
def test_what_comes_next_waits_until_the_app_has_let_go_of_everything(ran, then, last):
    ran.app = (0, then)
    bk_agent.run()
    assert ran == ["counted", "app", "released", last, "opened"]


def test_a_server_that_did_not_start_stays_counted(ran):
    ran.app = (1, "")
    assert bk_agent.run() == 1
    assert ran == ["counted", "app", "released"]


def test_so_does_a_part_that_cannot_be_loaded(ran):
    ran.app = ImportError("broken")
    with pytest.raises(ImportError):
        bk_agent.run()
    assert ran == ["counted", "app", "released"]


def test_the_version_before_is_put_back_instead_of_opening(ran, monkeypatch):
    monkeypatch.setattr(opening, "begin", lambda ask: True)
    assert bk_agent.run() == 0 and ran == []


def test_a_second_start_and_the_installers_question_count_nothing(ran, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["bk_agent.py", "--quit"])
    assert bk_agent.run() == 0 and "counted" not in ran
    monkeypatch.setattr(sys, "argv", ["bk_agent.py"])
    monkeypatch.setattr(single_instance, "is_open", lambda: True)
    monkeypatch.setattr(single_instance, "SingleInstance", lambda *_: type("Taken", (), {"acquired": False})())
    ran.clear()
    assert bk_agent.run() == 0
    assert ran == ["showed the other one", "opened"]  # opened() does nothing where nothing was counted

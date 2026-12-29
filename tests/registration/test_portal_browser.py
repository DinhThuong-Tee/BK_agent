"""Trình duyệt mở cổng của Trường: Chrome, máy không có thì Edge (docs/packaging_plan.md, 8e). Không mở trình duyệt thật."""
from __future__ import annotations

from types import SimpleNamespace

import pytest

from app.skill_runtime.academic_registration import guest_portal, qldt_portal


@pytest.fixture
def computer(monkeypatch):
    """``computer(installed)`` puts that set of browsers on the computer; returns what was opened: (browser, profile)."""
    opened = []

    def install(*installed, failure=None):
        def launch(profile, channel, **options):
            if channel not in installed:
                raise RuntimeError(f"BrowserType.launch_persistent_context: Chromium distribution '{channel}' is not found at C:\\x.exe")
            if failure:
                raise RuntimeError(failure)
            opened.append((channel, profile))
            return SimpleNamespace(pages=[SimpleNamespace(is_closed=lambda: False, set_default_timeout=lambda ms: None)],
                                   on=lambda *a: None, close=lambda: None)

        playwright = SimpleNamespace(chromium=SimpleNamespace(launch_persistent_context=launch), stop=lambda: None)
        monkeypatch.setattr("playwright.sync_api.sync_playwright", lambda: SimpleNamespace(start=lambda: playwright))
        return opened
    return install


@pytest.mark.parametrize("installed, browser, folder", [
    (("chrome", "msedge"), "chrome", "hust-browser"), (("msedge",), "msedge", "hust-browser-msedge")])
def test_edge_opens_the_portal_only_without_chrome_and_keeps_its_own_profile(computer, tmp_path, installed, browser, folder) -> None:
    opened = computer(*installed)
    qldt_portal.QldtPortal(profile=tmp_path / "hust-browser")._window()
    assert opened == [(browser, str(tmp_path / folder))]


def test_a_computer_without_either_is_told_what_to_install(computer, tmp_path) -> None:
    computer()
    answer = qldt_portal.QldtPortal(profile=tmp_path / "hust-browser").run("aggregate_result")
    assert answer["status"] == "unavailable" and "Chrome hay Edge" in answer["message"]


def test_a_chrome_that_fails_is_not_replaced_by_edge(computer, tmp_path) -> None:
    """The student is signed in there: another browser would ask them to sign in again and hide the real problem."""
    opened = computer("chrome", "msedge", failure="Target page, context or browser has been closed")
    with pytest.raises(RuntimeError, match="has been closed"):
        qldt_portal.QldtPortal(profile=tmp_path / "hust-browser")._window()
    assert opened == []


def test_a_guest_leaves_nothing_in_edge_either(computer, tmp_path, monkeypatch) -> None:
    opened = computer("msedge")
    monkeypatch.setattr(guest_portal, "GUEST_DIR", tmp_path / "guest-browser")
    monkeypatch.setattr(guest_portal.GuestPortal, "_aggregate_result", lambda self, wait, stop: self._window() and {"status": "finished"})
    assert guest_portal.read("aggregate_result") == {"status": "finished"}
    assert len(opened) == 1 and list((tmp_path / "guest-browser").iterdir()) == []

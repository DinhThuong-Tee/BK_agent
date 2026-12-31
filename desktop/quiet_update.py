"""A new version takes its place while the app sits in the tray and nobody uses it (owner, 2026-12-31). Closing the window
only hides it and shutting Windows down installs nothing, so many students never press the button nor «Thoát hẳn».

``run_due`` is a background job (app/core/background_jobs.py). The installer first copies the new version beside this one,
half a minute in which the student may come back, and then asks the app to quit: ``asked_to_quit`` looks once more, and an
app that is in use stays open with the version it has (the installer then ends with setup_program.NOT_SWAPPED).
"""
from __future__ import annotations

import logging
import threading
import time

from desktop.tray import Controller

log = logging.getLogger("bk_agent.desktop")
HIDDEN_FOR = 10 * 60.0  # seconds in the tray
PATIENCE = 5.0  # seconds a request may take to end when the installer asks
PAGE_ANSWERS = 5.0
UNSAVED = "Boolean(window.bkUnsaved && window.bkUnsaved())"  # web/src/layout/unsaved.ts


class QuietUpdate:
    def __init__(self, controller: Controller, window):
        self.controller = controller
        self.window = window
        self._told: str | None = None

    def run_due(self) -> None:
        from app.core.updates import service

        since = self.controller.hidden_since
        if since is None or time.monotonic() - since < HIDDEN_FOR or not service.may_install_unseen():
            return
        why = self.in_the_way()
        if why != self._told:  # once, not at every pass
            self._told = why
            if why:
                log.info("Desktop: a new version waits for %s", why)
        if why is None:
            log.info("Desktop: installing the new version from the tray")
            service.install(unseen=True)

    def asked_to_quit(self) -> None:
        """By an installer. One that the student started, or the uninstaller, is not kept waiting."""
        from app.core.updates import service

        if service.installing_unseen():
            deadline = time.monotonic() + PATIENCE
            while (why := self.in_the_way()) and self.controller.hidden_since is not None and time.monotonic() < deadline:
                time.sleep(0.2)
            if why:
                log.info("Desktop: not closed for the new version because of %s", why)
                return
        self.controller.quit()

    def in_the_way(self) -> str | None:
        from app.core import idle

        if self.controller.hidden_since is None:
            return "the open window"
        if self.controller.unread:
            return "an answer not read yet"
        if time.monotonic() < self.controller.draft_until:
            return "a draft"
        return idle.busy() or ("text not sent" if self._unsaved() else None)

    def _unsaved(self) -> bool:
        """What the student has typed in the hidden page. A page that does not answer counts as one that has."""
        answer = [True]

        def ask() -> None:
            try:
                answer[0] = bool(self.window.evaluate_js(UNSAVED))
            except Exception:  # noqa: BLE001 - the window is closing
                log.warning("Desktop: the page was not asked", exc_info=True)
        thread = threading.Thread(target=ask, name="bk-agent-unsaved", daemon=True)
        thread.start()
        thread.join(PAGE_ANSWERS)
        return answer[0]

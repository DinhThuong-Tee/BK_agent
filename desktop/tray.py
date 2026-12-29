"""BK-Agent in the Windows tray (docs/desktop_agent_plan.md, bước 2).

Closing the window only hides it: the app server keeps running until "Thoát hẳn".
The tray menu: Mở BK-Agent (also a double click), Chạy cùng Windows, Thoát hẳn.
Windows notifications (through the tray icon) when a long answer is ready or a draft waits for approval while the
window is not in front; they never contain the question or the answer (app/core/desktop_events.py).
"""
from __future__ import annotations

import json
import logging
import threading
from pathlib import Path
from typing import Callable

from app.core import entry
from app.core.desktop_events import TurnDone

log = logging.getLogger("bk_agent.desktop")
LONG_TURN_SECONDS = 15.0
APPROVAL = "BK-Agent đang chờ bạn duyệt một việc. Mở cửa sổ để xem rồi bấm Xác nhận hoặc Hủy."
ANSWERED = "BK-Agent đã trả lời xong."
TRAY_HINT = ("BK-Agent vẫn chạy ở khay hệ thống. Bấm đúp biểu tượng để mở lại; "
             "chuột phải → Thoát hẳn để tắt.")


def notification_for(event: TurnDone, foreground: bool) -> str | None:
    """What to tell the student about a finished turn, or None (the window is in front, or the turn was quick)."""
    if foreground:
        return None
    if event.needs_approval:
        return APPROVAL
    if event.seconds >= LONG_TURN_SECONDS:
        return ANSWERED
    return None


class Controller:
    """The tray's actions on the window and autostart. Every dependency is passed in (tests)."""

    def __init__(self, window, *, notify: Callable[[str], None], foreground: Callable[[], bool],
                 bring_forward: Callable[[], object], state_file: Path,
                 autostart_enabled: Callable[[], bool], set_autostart: Callable[[bool], None], app_url: str):
        self.window = window
        self.notify = notify
        self.foreground = foreground
        self.bring_forward = bring_forward
        self.state_file = state_file
        self.autostart_enabled = autostart_enabled
        self.set_autostart = set_autostart
        self.app_url = app_url
        self.quitting = False
        self.failed = False  # the app server did not start (shell.boot)
        self.then = ""  # what shell.main does once everything is closed: "update", "open", or nothing

    # --- window -----------------------------------------------------------------------------------------------
    def on_closing(self) -> bool:
        """pywebview's closing event: False keeps the app (the window hides); True only after Thoát hẳn."""
        if self.quitting:
            return True
        threading.Thread(target=self.window.hide, name="bk-agent-hide", daemon=True).start()
        if not self._state().get("tray_hint_shown"):
            self.notify(TRAY_HINT)
            self._save_state(tray_hint_shown=True)
        return False

    def open(self) -> None:
        self.window.show()
        self.window.maximize()  # un-minimize straight to full screen, as the window starts
        self.bring_forward()

    def show_page(self, path: str) -> None:
        """«Mở trong app» from a browser tab (app/core/desktop_events.py show_page, which checked ``path``): load the
        same page of this app in the window, then show it as the tray's Mở BK-Agent does."""
        self.window.load_url(self.app_url.rstrip("/") + entry.window_path(path))
        self.open()

    def quit(self) -> None:
        log.info("Desktop: asked to quit")
        self.quitting = True
        self.window.destroy()

    def leave(self) -> None:
        """«Thoát hẳn»: a new version that has arrived may take its place now (app/core/updates/service.py). Not when the
        installer asks the app to quit, nor when Windows ends."""
        self.then = "update"
        self.quit()

    def reopen(self) -> None:
        """The page «Ứng dụng» asked for it (app/core/app_page.py)."""
        self.then = "open"
        self.quit()

    # --- menu toggles -----------------------------------------------------------------------------------------
    def toggle_autostart(self) -> None:
        try:
            self.set_autostart(not self.autostart_enabled())
        except OSError:
            log.exception("Desktop: could not change the Windows startup entry")
            self.notify("Không đổi được cài đặt chạy cùng Windows.")

    # --- turns ------------------------------------------------------------------------------------------------
    def on_turn(self, event: TurnDone) -> None:
        message = notification_for(event, self.foreground())
        if message:
            self.notify(message)

    # --- small state file (data/desktop-state.json) ----------------------------------------------------------
    def _state(self) -> dict:
        try:
            value = json.loads(self.state_file.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            return {}
        return value if isinstance(value, dict) else {}

    def _save_state(self, **changes) -> None:
        try:
            self.state_file.parent.mkdir(parents=True, exist_ok=True)
            self.state_file.write_text(json.dumps({**self._state(), **changes}), encoding="utf-8")
        except OSError:
            log.warning("Desktop: could not save %s", self.state_file)


def build_icon(controller: Controller, icon_path: Path, title: str = "BK-Agent"):
    """The pystray icon and menu; run it with ``icon.run`` on its own thread."""
    import pystray
    from PIL import Image

    image = Image.open(icon_path) if icon_path.is_file() else Image.new("RGBA", (64, 64), (29, 78, 216, 255))
    item = pystray.MenuItem
    menu = pystray.Menu(
        item("Mở BK-Agent", lambda: controller.open(), default=True),
        pystray.Menu.SEPARATOR,
        item("Chạy cùng Windows", lambda: controller.toggle_autostart(), checked=lambda _: controller.autostart_enabled()),
        pystray.Menu.SEPARATOR,
        item("Thoát hẳn", lambda: controller.leave()),
    )
    return pystray.Icon("BK-Agent", image, title, menu)

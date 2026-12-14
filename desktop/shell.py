"""BK-Agent desktop window: the FastAPI app on 127.0.0.1:8000 in a background thread, shown in a pywebview window.

Started by ``bk_agent.py`` (the Desktop / Start Menu shortcuts run it with the venv's pythonw.exe, so there is no
console). The port stays 8000: the Google and mail OAuth redirects are registered for http://127.0.0.1:8000
(docs/desktop_agent_plan.md, ràng buộc 4.1). When the port is taken the app says so and stops; it never picks
another one.
"""
from __future__ import annotations

import ctypes
import logging
import os
import socket
import sys
import threading
import time
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
HOST, PORT = "127.0.0.1", 8000
URL = f"http://{HOST}:{PORT}/"
START_URL = URL + "?new=1"  # the chat page opens a new conversation when the window first loads
TITLE = "BK-Agent"
APP_ID = "BKAgent.Desktop"
ICON = Path(__file__).resolve().parent / "assets" / "bk-agent.ico"
STORAGE = ROOT / "data" / "webview"  # cookies and localStorage (theme, sidebar) survive a restart
START_TIMEOUT = 180.0
STOP_TIMEOUT = 20.0
log = logging.getLogger("bk_agent.desktop")

PORT_BUSY = (
    f"Cổng {PORT} đang bị một chương trình khác dùng, nên BK-Agent không mở được.\n\n"
    "Thường đó là BK-Copilot bản cũ (T:\\Studen_Rag) hoặc một lệnh uvicorn đang chạy. "
    "Tắt chương trình đó rồi mở lại BK-Agent.\n\n"
    f"BK-Agent không tự đổi cổng vì đăng nhập Google và hộp thư chỉ quay về 127.0.0.1:{PORT}."
)


def loading_page(message: str = "Đang khởi động BK-Agent…", detail: str = "Lần đầu có thể mất khoảng nửa phút.") -> str:
    import html

    return (
        "<!doctype html><html lang='vi'><head><meta charset='utf-8'><style>"
        "body{margin:0;min-height:100vh;display:grid;place-items:center;font-family:'Segoe UI',system-ui,sans-serif;"
        "background:#faf9f5;color:#1f1e1d}p{color:#73726c}"
        "@media(prefers-color-scheme:dark){body{background:#262624;color:#f5f4ef}p{color:#a6a39a}}</style></head>"
        f"<body><main style='text-align:center;padding:16px'><h2>{html.escape(message)}</h2>"
        f"<p>{html.escape(detail)}</p></main></body></html>"
    )


def splash_page() -> str:
    """The window while the app server starts (owner, 2026-12-02): only the logo (the same design as
    desktop/make_icon.py) with its prompt underline sweeping as a loading cue, no text on screen."""
    return (
        "<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>BK-Agent</title><style>"
        ":root{--bg:#faf9f5;--red:#b22222;--cream:#faf9f5}"
        "@media(prefers-color-scheme:dark){:root{--bg:#262624}}"
        "body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg)}"
        ".logo{position:relative;width:112px;height:112px;border-radius:22px;background:var(--red);"
        "display:grid;place-items:center;animation:breathe 1.8s ease-in-out infinite;"
        "box-shadow:0 10px 30px rgba(178,34,34,.25)}"
        ".logo b{font:700 52px 'Segoe UI',system-ui,sans-serif;color:var(--cream);letter-spacing:-1px;margin-top:-10px}"
        ".bar{position:absolute;left:30%;bottom:19%;width:40%;height:6px;border-radius:3px;overflow:hidden;"
        "background:rgba(250,249,245,.3)}"
        ".bar i{position:absolute;top:0;bottom:0;width:45%;border-radius:3px;background:var(--cream);"
        "animation:sweep 1.1s ease-in-out infinite alternate}"
        "@keyframes sweep{from{left:0}to{left:55%}}"
        "@keyframes breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.04)}}"
        "@media(prefers-reduced-motion:reduce){.logo{animation:none}.bar i{animation-duration:2.4s}}"
        ".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}"
        "</style></head><body><main role='status' aria-live='polite'>"
        "<div class='logo' aria-hidden='true'><b>BK</b><span class='bar'><i></i></span></div>"
        "<span class='sr'>Đang khởi động BK-Agent…</span></main></body></html>"
    )


def port_free(host: str = HOST, port: int = PORT) -> bool:
    """True when nothing listens on ``host:port`` (exclusive bind, so a server sharing the port is noticed too)."""
    with socket.socket(socket.AF_INET, socket.SOCK_STREAM) as probe:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            probe.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        try:
            probe.bind((host, port))
        except OSError:
            return False
    return True


def message_box(text: str, error: bool = True) -> None:
    """A Windows message box: under pythonw.exe there is no console to print to."""
    log.error(text) if error else log.info(text)
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10 if error else 0x40)


def detach_missing_streams() -> None:
    """pythonw.exe has no stdout/stderr; a library that prints would otherwise raise."""
    for name in ("stdout", "stderr"):
        if getattr(sys, name) is None:
            setattr(sys, name, open(os.devnull, "w", encoding="utf-8"))


def set_app_id() -> None:
    """Own taskbar group and icon instead of pythonw's."""
    if sys.platform == "win32":
        try:
            ctypes.windll.shell32.SetCurrentProcessExplicitAppUserModelID(APP_ID)
        except (AttributeError, OSError):
            pass


class Backend:
    """uvicorn in a daemon thread; ``stop`` asks it to exit, which runs the app's lifespan shutdown
    (``telegram_calendar.stop_worker`` and the QLĐT browser close in app/main.py)."""

    def __init__(self, app: str = "app.main:app", host: str = HOST, port: int = PORT):
        import uvicorn

        # log_config=None keeps run_local's handlers; access_log off: OAuth callback URLs carry one-time codes.
        self.server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, access_log=False, log_config=None))
        self.thread = threading.Thread(target=self._run, name="bk-agent-uvicorn", daemon=True)
        self.error: BaseException | None = None

    def _run(self) -> None:
        try:
            self.server.run()
        except BaseException as error:  # SystemExit from a failed startup included
            self.error = error
            log.exception("Desktop: the app server stopped with an error")

    def start(self) -> None:
        self.thread.start()

    def wait_ready(self, timeout: float = START_TIMEOUT, step: float = 0.2) -> bool:
        deadline = time.monotonic() + timeout
        while time.monotonic() < deadline:
            if self.server.started:
                return True
            if not self.thread.is_alive():
                return False
            time.sleep(step)
        return False

    def stop(self, timeout: float = STOP_TIMEOUT) -> None:
        self.server.should_exit = True
        if self.thread.is_alive():
            self.thread.join(timeout)


def boot(window, backend: Backend, on_failed=None) -> None:
    """Runs on pywebview's worker thread once the window exists: start the app, then show it."""
    backend.start()
    if backend.wait_ready():
        window.load_url(START_URL)
        return
    log_file = ROOT / "logs" / "app.log"
    window.load_html(loading_page("BK-Agent chưa khởi động được.", f"Xem chi tiết trong {log_file}, rồi đóng cửa sổ này."))
    if on_failed:
        on_failed()


def foreground_is(title: str = TITLE) -> bool:
    """True when the BK-Agent window is visible and in front (no notification is needed then)."""
    if sys.platform != "win32":
        return True
    from desktop.single_instance import find_window

    hwnd = find_window(title)
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return bool(hwnd) and user32.IsWindowVisible(hwnd) and user32.GetForegroundWindow() == hwnd


def parse_args(argv: list[str] | None = None):
    import argparse

    parser = argparse.ArgumentParser(prog="bk_agent.py", description="BK-Agent desktop app")
    parser.add_argument("--tray", action="store_true", help="start in the tray without showing the window (Windows startup)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    detach_missing_streams()
    os.chdir(ROOT)
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    set_app_id()
    args = parse_args(argv)

    from desktop.single_instance import ShowSignal, SingleInstance, bring_forward, signal_running

    instance = SingleInstance()
    if not instance.acquired:
        # The running app may be hidden in the tray: ask it to show itself; an older running copy has no listener.
        if not args.tray and not signal_running():
            bring_forward(TITLE)
        return 0
    show_signal = ShowSignal()
    try:
        from run_local import configure_logging

        configure_logging(console=not Path(sys.executable).name.lower().startswith("pythonw"))
        if not port_free():
            message_box(PORT_BUSY)
            return 1
        try:
            import webview
        except ImportError:
            message_box(r"Thiếu thư viện pywebview. Chạy: .\.venv\Scripts\python.exe -m pip install -r requirements.txt")
            return 1
        from app.core import desktop_events
        from skills.personal_calendar.scripts import telegram_calendar
        from desktop import autostart
        from desktop.bridge import DesktopApi, save_dialog
        from desktop.tray import Controller, build_icon

        webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # window.open and the like, if the page's hook misses
        webview.settings["ALLOW_DOWNLOADS"] = True  # fallback for a download the page's hook does not catch
        bridge = DesktopApi()
        window = webview.create_window(TITLE, html=splash_page(), js_api=bridge, width=1280, height=860,
                                       min_size=(720, 520), text_select=True, background_color="#faf9f5",
                                       hidden=args.tray, maximized=True)
        bridge._ask_save_path = save_dialog(window)
        icon_holder: list = []

        def notify(text: str) -> None:
            if icon_holder:
                try:
                    icon_holder[0].notify(text, TITLE)
                except Exception:  # noqa: BLE001 - a notification is never worth a crash
                    log.exception("Desktop: notification failed")

        controller = Controller(
            window, notify=notify, foreground=foreground_is, bring_forward=lambda: bring_forward(TITLE),
            state_file=ROOT / "data" / "desktop-state.json",
            reminders_paused=telegram_calendar.reminders_paused.is_set, pause_reminders=telegram_calendar.pause_reminders,
            autostart_enabled=autostart.enabled, set_autostart=autostart.set_enabled)
        window.events.closing += controller.on_closing
        tray = build_icon(controller, ICON, TITLE)
        icon_holder.append(tray)
        threading.Thread(target=tray.run, name="bk-agent-tray", daemon=True).start()
        show_signal.listen(controller.open)
        desktop_events.subscribe(controller.on_turn)

        def failed() -> None:
            controller.quitting = True  # nothing to keep running in the tray; closing the window ends the app
            controller.open()

        backend = Backend()
        STORAGE.mkdir(parents=True, exist_ok=True)
        log.info("Desktop: opening the window%s", " in the tray" if args.tray else "")
        try:
            webview.start(boot, (window, backend, failed), private_mode=False, storage_path=str(STORAGE),
                          icon=str(ICON) if ICON.is_file() else None)
        finally:
            log.info("Desktop: quitting, stopping the app server")
            desktop_events.unsubscribe(controller.on_turn)
            backend.stop()
            tray.stop()
        return 0
    finally:
        show_signal.close()
        instance.release()

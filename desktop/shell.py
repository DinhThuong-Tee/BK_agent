"""BK-Agent desktop window: the FastAPI app in a background thread, shown in a pywebview window.

Started by ``bk_agent.py`` (the Desktop / Start Menu shortcuts run it with pythonw.exe, so there is no console). Its
port comes from app/core/address.py: run from the repo it stays 8000 (Google clients of type Web are registered for
it), and when that is taken the app says so and stops; the packaged app takes another one. The same server also answers
on port 80 for the browser address http://bk-agent.localhost (owner, 2026-12-19); when port 80 is taken the app runs on
and the browser gets http://bk-agent.localhost:<the app's port>.
"""
from __future__ import annotations

import ctypes
import errno
import logging
import os
import socket
import subprocess
import sys
import threading
import time
from pathlib import Path

from app.core import address
from app.core.address import HOST, WEB_PORT
from app.core.paths import HOME, PACKAGED, PROGRAM, missing_part

WEB_HOST = "bk-agent.localhost"  # http_guard.WEB_HOST: the browser's address, without a port
START_PAGE = "/?new=1"  # the chat page opens a new conversation when the window first loads
TITLE = "BK-Agent"
APP_ID = "BKAgent.Desktop"
ICON = Path(__file__).resolve().parent / "assets" / "bk-agent.ico"
STORAGE = HOME / "data" / "webview"  # cookies and localStorage (theme, sidebar) survive a restart
START_TIMEOUT = 180.0
STOP_TIMEOUT = 20.0
log = logging.getLogger("bk_agent.desktop")


def port_busy() -> str:
    """Only from the repo: the packaged app takes another port (address.choose)."""
    port = address.app_port()
    return (f"Cổng {port} đang bị một chương trình khác dùng, nên BK-Agent không mở được.\n\n"
            "Thường đó là BK-Copilot bản cũ (T:\\Studen_Rag) hoặc một lệnh uvicorn đang chạy. "
            "Tắt chương trình đó rồi mở lại BK-Agent.\n\n"
            f"BK-Agent chạy từ repo không tự đổi cổng vì đăng nhập Google và hộp thư chỉ quay về {HOST}:{port}.")


def splash_page() -> str:
    """The window while the app server starts (owner, 2026-12-02): only the logo (the same design as
    desktop/make_icon.py and web/src/layout/Logo.tsx) with its spark pulsing as a loading cue, no text on screen."""
    return (
        "<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>BK-Agent</title><style>"
        ":root{--bg:#f4f6fa;--blue:#1d4ed8;--ink:#ffffff}"
        "@media(prefers-color-scheme:dark){:root{--bg:#0b1120}}"
        "body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg)}"
        ".logo{display:block;width:112px;height:112px;animation:breathe 1.8s ease-in-out infinite;"
        "filter:drop-shadow(0 10px 24px rgba(29,78,216,.3))}"
        ".logo .bg{fill:var(--blue)}"
        ".logo .ink{fill:none;stroke:var(--ink);stroke-width:1.8;stroke-linecap:round;stroke-linejoin:round}"
        ".logo .spark{fill:var(--ink);transform-origin:16px 7.1px;animation:spark 1.1s ease-in-out infinite alternate}"
        "@keyframes spark{from{opacity:.35;transform:scale(.75)}to{opacity:1;transform:scale(1.15)}}"
        "@keyframes breathe{0%,100%{transform:scale(1)}50%{transform:scale(1.04)}}"
        "@media(prefers-reduced-motion:reduce){.logo{animation:none}.logo .spark{animation-duration:2.4s}}"
        ".sr{position:absolute;width:1px;height:1px;overflow:hidden;clip:rect(0 0 0 0)}"
        "</style></head><body><main role='status' aria-live='polite'>"
        "<svg class='logo' viewBox='0 0 32 32' aria-hidden='true'><rect class='bg' width='32' height='32' rx='9'/>"
        "<path class='ink' d='M7.5 12.4c2.9-1.3 5.8-1.1 8.5.7 2.7-1.8 5.6-2 8.5-.7v11c-2.9-1.3-5.8-1.1-8.5.7"
        "-2.7-1.8-5.6-2-8.5-.7Z'/><path class='ink' d='M16 13.1v11'/>"
        "<path class='spark' d='M16 4.3l.95 1.85 1.85.95-1.85.95L16 9.9l-.95-1.85-1.85-.95 1.85-.95Z'/></svg>"
        "<span class='sr'>Đang khởi động BK-Agent…</span></main></body></html>"
    )


def bind(host: str, port: int) -> socket.socket:
    """A socket on ``host:port`` that no other program can share; OSError when it is taken."""
    sock = socket.socket(socket.AF_INET6 if ":" in host else socket.AF_INET, socket.SOCK_STREAM)
    try:
        if hasattr(socket, "SO_EXCLUSIVEADDRUSE"):
            sock.setsockopt(socket.SOL_SOCKET, socket.SO_EXCLUSIVEADDRUSE, 1)
        sock.bind((host, port))
    except OSError:
        sock.close()
        raise
    return sock


def bind_web(port: int) -> list[socket.socket]:
    """The loopback sockets of the browser address, or [] when another program holds the port. Browsers may try ::1
    first for a *.localhost name, so it is taken too; a machine without IPv6 does with 127.0.0.1."""
    sockets: list[socket.socket] = []
    for host in (HOST, "::1"):
        try:
            sockets.append(bind(host, port))
        except OSError as error:
            if host == "::1" and error.errno in (errno.EADDRNOTAVAIL, errno.EAFNOSUPPORT):
                continue
            for sock in sockets:
                sock.close()
            log.warning("Desktop: port %s is taken (%s); the browser address keeps port %s", port, error,
                        address.app_port())
            return []
    return sockets


def message_box(text: str, error: bool = True) -> None:
    """A Windows message box: under pythonw.exe there is no console to print to."""
    log.error(text) if error else log.info(text)
    if sys.platform == "win32":
        ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x10 if error else 0x40)


def ask_box(text: str) -> bool:
    """The same with OK and Cancel: True for OK."""
    return sys.platform == "win32" and ctypes.windll.user32.MessageBoxW(None, text, TITLE, 0x41) == 1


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
    (``background_jobs.stop`` and the QLĐT browser close in app/main.py)."""

    def __init__(self, app: str = "app.main:app", host: str = HOST, port: int | None = None,
                 web_port: int | None = None):
        import uvicorn

        port = address.app_port() if port is None else port
        self.host, self.port, self.web_port = host, port, web_port
        self.on_web_port = False

        # log_config=None keeps run_local's handlers; access_log off: OAuth callback URLs carry one-time codes.
        self.server = uvicorn.Server(uvicorn.Config(app, host=host, port=port, access_log=False, log_config=None))
        self.thread = threading.Thread(target=self._run, name="bk-agent-uvicorn", daemon=True)
        self.error: BaseException | None = None

    def _run(self) -> None:
        sockets: list[socket.socket] = []
        try:
            sockets.append(bind(self.host, self.port))
            web = bind_web(self.web_port) if self.web_port else []
            self.on_web_port = bool(web)
            sockets += web
            self.server.run(sockets=sockets)
        except BaseException as error:  # SystemExit from a failed startup included
            self.error = error
            log.exception("Desktop: the app server stopped with an error")
        finally:
            for sock in sockets:
                sock.close()

    def web_url(self) -> str:
        """The address for the system browser, without a trailing slash."""
        port = self.web_port if self.on_web_port else self.port
        return f"http://{WEB_HOST}" + ("" if port == 80 else f":{port}")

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
    """Runs on pywebview's worker thread once the window exists: start the app, then show it. ``on_failed`` readies the
    buttons of the page that says it did not start.

    pywebview loads ``window.real_url``, else ``window.html``, when WebView2 has come up. That can be after this, when the
    server fails at once or WebView2 is slow, so both name the page to show too: else the logo would cover it for good."""
    from app.core import entry

    backend.start()
    if backend.wait_ready():
        window.real_url = address.app_url() + entry.window_path(START_PAGE)
        window.load_url(window.real_url)
        return
    from app.core.updates import opening
    from desktop import trouble

    window.html = trouble.page(opening.version_before())
    window.load_html(window.html)
    if on_failed:
        on_failed()


def let_windows_end(window) -> None:
    """Signing out or shutting down closes the window for good. Without this it would hide in the tray as on «×», and Windows
    would say that BK-Agent keeps the computer from shutting down."""
    if sys.platform != "win32":
        return
    from System.Windows.Forms import CloseReason  # there once pywebview has loaded .NET

    def closing(_sender, args) -> None:
        if args.CloseReason == CloseReason.WindowsShutDown:
            args.Cancel = False

    window.native.FormClosing += closing  # after pywebview's own, which has asked Controller.on_closing


def open_again() -> None:
    from desktop.autostart import pythonw

    apart = getattr(subprocess, "DETACHED_PROCESS", 0) | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0)
    subprocess.Popen([str(pythonw()), "-X", "utf8", str(PROGRAM / "bk_agent.py")], cwd=PROGRAM, creationflags=apart,
                     stdin=subprocess.DEVNULL, stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)


def foreground_is(title: str = TITLE) -> bool:
    """True when this app's window is visible and in front (no notification is needed then)."""
    if sys.platform != "win32":
        return True
    from desktop.single_instance import find_window

    hwnd = find_window(title, process=os.getpid())
    user32 = ctypes.windll.user32
    user32.GetForegroundWindow.restype = ctypes.c_void_p
    return bool(hwnd) and user32.IsWindowVisible(hwnd) and user32.GetForegroundWindow() == hwnd


def parse_args(argv: list[str] | None = None):
    import argparse

    parser = argparse.ArgumentParser(prog="bk_agent.py", description="BK-Agent desktop app")
    parser.add_argument("--tray", action="store_true", help="start in the tray without showing the window (Windows startup)")
    parser.add_argument("--quit", action="store_true", help="ask the running app to quit and wait for it (the installer)")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    detach_missing_streams()
    os.chdir(PROGRAM)
    if str(PROGRAM) not in sys.path:
        sys.path.insert(0, str(PROGRAM))
    set_app_id()
    args = parse_args(argv)

    from desktop.single_instance import QUIT_EVENT_NAME, SHOW_EVENT_NAME, Signal, SingleInstance, bring_forward, quit_running, signal_running

    if args.quit:
        return 0 if quit_running() else 1
    instance = SingleInstance()
    if not instance.acquired:
        # The running app may be hidden in the tray: ask it to show itself; an older running copy has no listener.
        if not args.tray and not signal_running():
            bring_forward(TITLE)
        return 0
    show_signal, quit_signal = Signal(SHOW_EVENT_NAME), Signal(QUIT_EVENT_NAME)
    try:
        code, then = _run(args, show_signal, quit_signal)
    finally:
        show_signal.close()
        quit_signal.close()
        instance.release()
    if then == "open":
        open_again()
    elif then == "update":
        from app.core.updates import service

        service.install_when_quitting()
    return code


def _run(args, show_signal, quit_signal) -> tuple[int, str]:
    """The app from its first file to its last: the exit code, and what to do next (Controller.then)."""
    from app.core import backup

    trouble = backup.do_what_was_asked()  # before anything opens a file of the data folder, the log included
    from run_local import configure_logging

    configure_logging(console=not Path(sys.executable).name.lower().startswith("pythonw"))
    if trouble:
        message_box(trouble)
    address.choose()
    if not PACKAGED and not address.port_free(address.app_port()):
        message_box(port_busy())
        return 1, ""
    try:
        import webview
    except ImportError:
        message_box(missing_part("phần cửa sổ", r"Chạy: .\.venv\Scripts\python.exe -m pip install -r requirements.txt"))
        return 1, ""
    from app.core import desktop_events, folder_picker
    from app.core.updates import opening
    from desktop import autostart, webview2
    from desktop.bridge import DesktopApi, folder_dialog, save_dialog
    from desktop.single_instance import bring_forward
    from desktop.tray import Controller, build_icon
    from desktop.trouble import AfterFailure

    threading.excepthook = lambda failed: log.error("Desktop: %s stopped with an error", getattr(failed.thread, "name", "a thread"), exc_info=(
        failed.exc_type, failed.exc_value, failed.exc_traceback))  # pythonw has no console: it would be lost
    if not webview2.ready(tell=message_box, ask=ask_box):
        opening.opened()  # Windows lacks a part: that is no fault of this version
        return 1, ""
    webview.settings["OPEN_EXTERNAL_LINKS_IN_BROWSER"] = True  # window.open and the like, if the page's hook misses
    webview.settings["ALLOW_DOWNLOADS"] = True  # fallback for a download the page's hook does not catch
    backend = Backend(web_port=WEB_PORT)
    bridge = DesktopApi(web_url=backend.web_url)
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
        window, notify=notify, foreground=foreground_is, bring_forward=lambda: bring_forward(TITLE, os.getpid()),
        state_file=HOME / "data" / "desktop-state.json",
        autostart_enabled=autostart.enabled, set_autostart=autostart.set_enabled, app_url=address.app_url())
    window.events.closing += controller.on_closing
    window.events.before_show += lambda: let_windows_end(window)
    tray = build_icon(controller, ICON, TITLE)
    icon_holder.append(tray)
    threading.Thread(target=tray.run, name="bk-agent-tray", daemon=True).start()
    show_signal.listen(controller.open)
    quit_signal.listen(controller.quit)
    desktop_events.subscribe(controller.on_turn)
    desktop_events.subscribe_pages(controller.show_page)  # «Mở trong app» from a browser tab
    desktop_events.set_opener(controller.reopen)
    folder_picker.register(folder_dialog(window, controller.open))

    def failed() -> None:
        controller.failed = controller.quitting = True  # nothing to keep running in the tray; closing the window ends the app
        bridge._after_failure = AfterFailure(again=controller.reopen, back=opening.go_back, close=controller.quit,
                                             ask_save_path=save_dialog(window))
        controller.open()

    # The MCP server mcp_servers opens and closes with the app; the agent loop reads through it with the app's own
    # key (app/core/mcp/server_link.py). Port busy: logged, the app runs on.
    from app.core import entry
    from app.core.mcp import old_places, server_link

    old_places.move()  # the student's servers and switches, kept among the code until 2026-12-29
    entry.guard(server_link.KEY)  # before the app server starts (boot)
    server_link.start()  # a port check and a Popen: no wait for the server itself
    STORAGE.mkdir(parents=True, exist_ok=True)
    log.info("Desktop: opening the window%s", " in the tray" if args.tray else "")
    try:
        webview.start(boot, (window, backend, failed), private_mode=False, storage_path=str(STORAGE),
                      icon=str(ICON) if ICON.is_file() else None)
    finally:
        log.info("Desktop: quitting, stopping the app server")
        desktop_events.unsubscribe(controller.on_turn)
        desktop_events.unsubscribe_pages(controller.show_page)
        desktop_events.set_opener(None)
        folder_picker.register(None)
        backend.stop()
        server_link.stop()
        tray.stop()
    return int(controller.failed), controller.then

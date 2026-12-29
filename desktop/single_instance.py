"""One BK-Agent at a time on one data folder: a named Windows mutex, and a second launch brings the first window forward.

The names carry ``mark``: none for the app run from the repo on its own data, ``.App`` for the packaged app on the data
folder it always uses (scripts/release/bk-agent.iss waits for that mutex), else a short hash of the data folder. So the
packaged app, the repo's and a trial on an empty folder can be open side by side, never two on the same files."""
from __future__ import annotations

import ctypes
import hashlib
import os
import sys
import time
from ctypes import wintypes

from app.core import paths


def mark() -> str:
    if not os.environ.get(paths.HOME_VARIABLE, "").strip():
        return ".App" if paths.PACKAGED else ""
    return "." + hashlib.sha256(str(paths.HOME).casefold().encode("utf-8")).hexdigest()[:12]


MUTEX_NAME = "Local\\BK-Agent.Desktop" + mark()
ERROR_ALREADY_EXISTS = 183
SYNCHRONIZE = 0x00100000
SW_RESTORE, SW_SHOW = 9, 5
# pywebview's WinForms window; filtering on it keeps an Explorer window on the T:\BK-Agent folder (same title) out.
WINDOW_CLASS_PREFIX = "WindowsForms10."


class SingleInstance:
    """Holds the mutex while alive. ``acquired`` is False when another BK-Agent already owns it."""

    def __init__(self, name: str = MUTEX_NAME):
        self.handle = None
        self.acquired = True
        if sys.platform != "win32":
            return
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel32.CreateMutexW.restype = wintypes.HANDLE
        kernel32.CreateMutexW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.LPCWSTR)
        self.handle = kernel32.CreateMutexW(None, False, name)
        self.acquired = bool(self.handle) and ctypes.get_last_error() != ERROR_ALREADY_EXISTS
        if self.handle and not self.acquired:
            self.release()

    def release(self) -> None:
        if self.handle:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(self.handle))
            self.handle = None


def is_open(name: str = MUTEX_NAME) -> bool:
    """Whether a BK-Agent holds the mutex now. It does not take the mutex, not even for a moment."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.OpenMutexW.restype = wintypes.HANDLE
    kernel32.OpenMutexW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    handle = kernel32.OpenMutexW(SYNCHRONIZE, False, name)
    if handle:
        kernel32.CloseHandle(wintypes.HANDLE(handle))
    return bool(handle)


def find_window(title: str, class_prefix: str = WINDOW_CLASS_PREFIX, process: int | None = None) -> int | None:
    """The top-level window called exactly ``title`` whose class starts with ``class_prefix``; ``process``: only one of
    that process (another BK-Agent, on other data, has the same title)."""
    if sys.platform != "win32":
        return None
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    found: list[int] = []
    callback_type = ctypes.WINFUNCTYPE(wintypes.BOOL, wintypes.HWND, wintypes.LPARAM)

    def visit(hwnd, _lparam):
        text, klass = ctypes.create_unicode_buffer(256), ctypes.create_unicode_buffer(256)
        user32.GetWindowTextW(hwnd, text, 256)
        user32.GetClassNameW(hwnd, klass, 256)
        owner = wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(owner))
        if text.value == title and klass.value.startswith(class_prefix) and process in (None, owner.value):
            found.append(hwnd)
            return False
        return True

    user32.EnumWindows(callback_type(visit), 0)
    return found[0] if found else None


def bring_forward(title: str, process: int | None = None) -> bool:
    """Restore and focus the running BK-Agent window; False when it cannot be found (still starting up)."""
    hwnd = find_window(title, process=process)
    if not hwnd:
        return False
    user32 = ctypes.WinDLL("user32")
    user32.ShowWindow(wintypes.HWND(hwnd), SW_RESTORE if user32.IsIconic(wintypes.HWND(hwnd)) else SW_SHOW)
    user32.SetForegroundWindow(wintypes.HWND(hwnd))
    return True


SHOW_EVENT_NAME = r"Local\BK-Agent.Show" + mark()
QUIT_EVENT_NAME = r"Local\BK-Agent.Quit" + mark()
EVENT_MODIFY_STATE = 0x0002
WAIT_OBJECT_0 = 0


class Signal:
    """A named Windows event that a second launch sets: the running app shows its window, also from the tray
    (SHOW_EVENT_NAME), or quits (QUIT_EVENT_NAME, for the installer).

    ``listen`` runs ``on_signal`` on a daemon thread each time the event is set; ``close`` ends it."""

    def __init__(self, name: str):
        self.name = name
        self.handle = None
        self._closed = False
        if sys.platform == "win32":
            kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
            kernel32.CreateEventW.restype = wintypes.HANDLE
            kernel32.CreateEventW.argtypes = (wintypes.LPVOID, wintypes.BOOL, wintypes.BOOL, wintypes.LPCWSTR)
            self.handle = kernel32.CreateEventW(None, False, False, name)  # auto-reset, not set

    def listen(self, on_signal, poll_ms: int = 500):
        import threading

        def run():
            kernel32 = ctypes.WinDLL("kernel32")
            kernel32.WaitForSingleObject.restype = wintypes.DWORD
            kernel32.WaitForSingleObject.argtypes = (wintypes.HANDLE, wintypes.DWORD)
            while not self._closed and self.handle:
                if kernel32.WaitForSingleObject(self.handle, poll_ms) == WAIT_OBJECT_0 and not self._closed:
                    on_signal()
        thread = threading.Thread(target=run, name="bk-agent-signal", daemon=True)
        thread.start()
        return thread

    def close(self) -> None:
        self._closed = True
        if self.handle:
            ctypes.WinDLL("kernel32").CloseHandle(wintypes.HANDLE(self.handle))
            self.handle = None


def signal_running(name: str = SHOW_EVENT_NAME) -> bool:
    """From a second launch: set the event of the running BK-Agent, which shows its window. False when no app listens."""
    if sys.platform != "win32":
        return False
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenEventW.restype = wintypes.HANDLE
    kernel32.OpenEventW.argtypes = (wintypes.DWORD, wintypes.BOOL, wintypes.LPCWSTR)
    kernel32.SetEvent.argtypes = (wintypes.HANDLE,)
    handle = kernel32.OpenEventW(EVENT_MODIFY_STATE, False, name)
    if not handle:
        return False
    try:
        return bool(kernel32.SetEvent(handle))
    finally:
        kernel32.CloseHandle(wintypes.HANDLE(handle))


def quit_running(seconds: float = 45.0, mutex: str = MUTEX_NAME, event: str = QUIT_EVENT_NAME) -> bool:
    """Ask the running BK-Agent to quit, as «Thoát hẳn» does, and wait: True when none is open any more."""
    asked, deadline = False, time.monotonic() + seconds
    while True:
        instance = SingleInstance(mutex)
        if instance.acquired:
            instance.release()
            return True
        asked = asked or signal_running(event)  # an app that is still starting does not listen yet
        if time.monotonic() >= deadline:
            return False
        time.sleep(0.3)

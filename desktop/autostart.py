r"""Start BK-Agent with Windows: a value under HKCU\Software\Microsoft\Windows\CurrentVersion\Run (current user only,
no admin rights). The command starts the app straight into the tray (``--tray``), so reminders run without a window.
Switched on and off from the tray menu ("Chạy cùng Windows").
"""
from __future__ import annotations

import sys
from pathlib import Path

from app.core.paths import PROGRAM

RUN_KEY = r"Software\Microsoft\Windows\CurrentVersion\Run"
VALUE_NAME = "BK-Agent"


def pythonw() -> Path:
    """The Python without a console beside the one running now: the repo's .venv, or the packaged app's own."""
    return Path(sys.executable).with_name("pythonw.exe")


def command(root: Path = PROGRAM) -> str:
    return f'"{pythonw()}" -X utf8 "{root / "bk_agent.py"}" --tray'


def _open(write: bool, key: str):
    import winreg

    access = winreg.KEY_SET_VALUE | winreg.KEY_QUERY_VALUE if write else winreg.KEY_QUERY_VALUE
    if write:
        return winreg.CreateKeyEx(winreg.HKEY_CURRENT_USER, key, 0, access)
    return winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, access)


def current(key: str = RUN_KEY, name: str = VALUE_NAME) -> str | None:
    """The registered command, or None."""
    if sys.platform != "win32":
        return None
    import winreg

    try:
        with _open(False, key) as handle:
            value, kind = winreg.QueryValueEx(handle, name)
    except OSError:
        return None
    return value if kind in (winreg.REG_SZ, winreg.REG_EXPAND_SZ) and isinstance(value, str) else None


def enabled(key: str = RUN_KEY, name: str = VALUE_NAME, root: Path = PROGRAM) -> bool:
    """On only when the value starts this copy of the app (a value left by a moved or old copy counts as off). Case
    does not count: ``sys.executable`` is written the way the app was started, «t:\\» or «T:\\»."""
    return (current(key, name) or "").casefold() == command(root).casefold()


def set_enabled(on: bool, key: str = RUN_KEY, name: str = VALUE_NAME, root: Path = PROGRAM) -> None:
    if sys.platform != "win32":
        return
    import winreg

    with _open(True, key) as handle:
        if on:
            winreg.SetValueEx(handle, name, 0, winreg.REG_SZ, command(root))
        else:
            try:
                winreg.DeleteValue(handle, name)
            except FileNotFoundError:
                pass

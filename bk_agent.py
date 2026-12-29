r"""BK-Agent desktop app: the window and the app server in one process.

    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py     # no console (what the shortcuts run)
    .\.venv\Scripts\python.exe -X utf8 bk_agent.py      # with a console, for debugging
    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py --tray  # straight to the tray (the Windows startup entry)
    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py --quit  # close the running app and wait for it (the installer)

Closing the window hides it to the tray; reminders keep running until the tray's "Thoát hẳn".

Shortcuts: .\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts
"""
import ctypes
import sys

# Before anything else of the app, which may be what is broken: these need little more than the standard library.
from app.core.updates import opening
from desktop import single_instance


def ask(text: str) -> bool:
    """A Windows box with OK and Cancel: True for OK."""
    return ctypes.windll.user32.MessageBoxW(None, text, "BK-Agent", 0x31) == 1


def run() -> int:
    if "--quit" not in sys.argv and not single_instance.is_open() and opening.begin(ask):
        return 0  # the version before is being put back
    from desktop.shell import main

    code = main()
    if not code:
        opening.opened()
    return code


if __name__ == "__main__":
    sys.exit(run())

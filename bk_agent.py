r"""BK-Agent desktop app: the window and the app server in one process.

    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py     # no console (what the shortcuts run)
    .\.venv\Scripts\python.exe -X utf8 bk_agent.py      # with a console, for debugging
    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py --tray  # straight to the tray (the Windows startup entry)
    .\.venv\Scripts\pythonw.exe -X utf8 bk_agent.py --quit  # close the running app and wait for it (the installer)

Closing the window hides it to the tray; reminders keep running until the tray's "Thoát hẳn".

Shortcuts: .\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts
"""
import sys

from desktop.shell import main

if __name__ == "__main__":
    sys.exit(main())

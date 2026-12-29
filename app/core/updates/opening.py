"""Does the app still open? ``bk_agent.py`` asks here before it imports anything else of the app, so that a new version that
fails twice in a row can offer the one before (docs/packaging_plan.md, 8f). Only the standard library, app/core/paths.py and files.py.

``data/opening.json``: ``version`` that opened last or is trying to, ``before`` it, how many times in a row it ``failed``,
and the version ``refused``: the student went back from it, so it is not offered again (service.py).

The data stays as it is: a new version only ever adds to the files (app/core/sqlite_db.py), so the one before reads them.
"""
from __future__ import annotations

import json
from typing import Callable

from app.core import paths
from app.core.files import put_in_place
from app.core.updates import setup_program

FILE = paths.HOME / "data" / "opening.json"
FAILURES = 2
_trying = False


def read() -> dict:
    try:
        found = json.loads(FILE.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _write(state: dict) -> None:
    """Best effort: a disk that is full or read-only must not keep the app from opening."""
    try:
        FILE.parent.mkdir(parents=True, exist_ok=True)
        partial = FILE.with_suffix(".tmp")
        partial.write_text(json.dumps(state), encoding="utf-8")
        put_in_place(partial, FILE)
    except OSError:
        pass


def begin(ask: Callable[[str], bool]) -> bool:
    """Called at every start. True: the student went back, the installer of the version before is running and this process
    has nothing more to do."""
    global _trying
    if not paths.PACKAGED:
        return False
    state = read()
    if state.get("version") != paths.APP_VERSION:  # the first start of this version
        state = {"version": paths.APP_VERSION, "before": state.get("version"), "failed": 0, "refused": state.get("refused")}
    before, failed = _to_go_back_to(state), int(state.get("failed") or 0)
    if failed >= FAILURES and before and ask(
            f"BK-Agent {paths.APP_VERSION} không mở được {failed} lần liền.\n\n"
            f"Bấm OK để quay lại bản {before}: mất khoảng một phút, dữ liệu của bạn giữ nguyên.\n"
            "Bấm Cancel để thử mở lại bản này."):
        if go_back():
            return True
    _trying = True
    _write({**state, "failed": failed + 1})
    return False


def _to_go_back_to(state: dict) -> str | None:
    before = state.get("before")
    older = bool(paths.version_key(before)) and paths.version_key(before) < paths.version_key(paths.APP_VERSION)
    return before if older and setup_program.file_of(before).is_file() else None


def version_before() -> str | None:
    """The version the student can go back to: its installer is still here."""
    return _to_go_back_to(read()) if paths.PACKAGED else None


def go_back() -> bool:
    """Run the installer of the version before, which waits for the app to close and opens that version. False: Windows or an
    antivirus refuses it, or there is none."""
    before = version_before()
    if before is None:
        return False
    try:
        setup_program.run(before, "/SILENT", "/OPEN=1")
    except OSError:
        return False
    _write({"version": before, "before": None, "failed": 0, "refused": paths.APP_VERSION})
    return True


def opened() -> None:
    """The page in the window has reached the server, or the app was closed as usual: what ``begin`` counted was no failure."""
    global _trying
    if _trying:
        _trying = False
        _write({**read(), "failed": 0})

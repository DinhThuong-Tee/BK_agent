"""What the page in the desktop window may ask of Python (``window.pywebview.api``; see web/src/desktop.ts).

Only eight things: open a link outside the window, open a page of this app in the browser («Mở trên web», at the
address the shell serves there), save a text file the page offers for download (the form draft
.txt, the class timetable .ics), save a skill's folder as a .zip (the Skills page's «Tải về»), save a file a
skill's script wrote (.xlsx, .pdf, .csv, .txt; the script card's «Lưu về máy»), save a copy of the student's data
(the page «Ứng dụng»), choose the agent's work folder in Windows' own dialog (app/core/folder_picker.py; it takes no path from
the page), and the buttons of the window that says the app did not start (desktop/trouble.py). Every argument
comes from the page, so all are checked here: a link must be http(s) or mailto (never file:, a program or a UNC
path), a file name is reduced to a plain name before the Save dialog suggests it, and a .zip must be a ZIP.
"""
from __future__ import annotations

import base64
import binascii
import logging
import os
import re
import webbrowser
from pathlib import Path
from typing import Callable
from urllib.parse import urlsplit

log = logging.getLogger(__name__)
MAX_URL = 8000
MAX_TEXT = 1_000_000  # the form draft is a few kB
MAX_ZIP = 20 * 1024 * 1024  # a skill's folder is well under 1 MB
DEFAULT_NAME = "ban-nhap.txt"
DEFAULT_ZIP = "skill.zip"
_UNSAFE = re.compile(r'[<>:"/\\|?*\x00-\x1f]')
TEXT_SUFFIXES = (".txt", ".ics")  # what save_text writes; any other name gets ".txt" added
_RESERVED = {"con", "prn", "aux", "nul", *(f"com{i}" for i in range(1, 10)), *(f"lpt{i}" for i in range(1, 10))}


def external_target(url: object) -> str | None:
    """``url`` if the system may open it (http/https with a host, or mailto), else None."""
    if not isinstance(url, str) or not url or len(url) > MAX_URL or any(ch in url for ch in "\r\n\x00"):
        return None
    try:
        parts = urlsplit(url)
    except ValueError:
        return None
    scheme = parts.scheme.lower()
    if scheme in ("http", "https") and parts.hostname:
        return url
    if scheme == "mailto":
        return url
    return None


def safe_filename(name: object, default: str = DEFAULT_NAME, suffixes: tuple[str, ...] = TEXT_SUFFIXES) -> str:
    """A plain file name for the Save dialog ending in one of ``suffixes`` (else the first is added): no folders, no
    characters Windows refuses, no device names."""
    text = name if isinstance(name, str) else ""
    text = _UNSAFE.sub("_", Path(text.replace("\\", "/")).name).strip(" .")
    stem = text.rsplit(".", 1)[0] if "." in text else text
    if not text or stem.lower() in _RESERVED:
        return default
    if not text.lower().endswith(suffixes):
        text += suffixes[0]
    return text[:120]


def _open_with_system(url: str) -> None:
    if url.lower().startswith("mailto:"):
        os.startfile(url)  # the Windows default mail app  # noqa: S606
    else:
        webbrowser.open(url, new=2)


class DesktopApi:
    """Exposed to the page as ``window.pywebview.api``. pywebview skips names that start with ``_``."""

    def __init__(self, ask_save_path: Callable[[str], str | None] | None = None,
                 opener: Callable[[str], None] = _open_with_system,
                 web_url: Callable[[], str] | None = None):
        self._ask_save_path = ask_save_path
        self._opener = opener
        self._web_url = web_url  # shell.Backend.web_url: known only once the server has its ports
        self._after_failure: Callable[[object], str] | None = None  # shell.boot, when the app server did not start

    def after_failure(self, button: str) -> str:
        """Nothing while the app runs: only the page of trouble.py has these buttons."""
        return self._after_failure(button) if self._after_failure else ""

    def open_web(self, path: str) -> bool:
        """Open ``path`` of this app in the system browser, at the app's browser address."""
        from app.core import entry
        from app.core.desktop_events import safe_page_path

        target = safe_page_path(path)
        if target is None or self._web_url is None:
            log.warning("Desktop: refused to open a page on the web")
            return False
        return self.open_external(self._web_url() + entry.browser_path(target))

    def open_external(self, url: str) -> bool:
        target = external_target(url)
        if target is None:
            log.warning("Desktop: refused to open a link with an unsupported scheme")
            return False
        try:
            self._opener(target)
            return True
        except OSError:
            log.exception("Desktop: could not open a link outside the window")
            return False

    def pick_folder(self) -> dict:
        """Ask for the work folder and keep it: {"path", "error"}; both empty when cancelled."""
        from app.core import folder_picker

        try:
            return folder_picker.pick()
        except folder_picker.Unavailable as failure:
            return {"path": "", "error": str(failure)}

    def save_text(self, name: str, text: str) -> str:
        """Ask where to save, then write ``text`` as UTF-8. Returns the path, or "" when cancelled or refused."""
        if not isinstance(text, str) or len(text) > MAX_TEXT or self._ask_save_path is None:
            return ""
        path = self._ask_save_path(safe_filename(name))
        if not path:
            return ""
        Path(path).write_text(text.replace("\r\n", "\n"), encoding="utf-8", newline="\r\n")  # Notepad-friendly
        return str(path)

    def save_zip(self, name: str, data: str) -> str:
        """Ask where to save, then write ``data`` (base64 of a ZIP file) as it is. Returns the path, or "" when
        cancelled or refused (not base64, not a ZIP, too large)."""
        if not isinstance(data, str) or len(data) > MAX_ZIP * 4 // 3 + 4 or self._ask_save_path is None:
            return ""
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            return ""
        if not raw.startswith(b"PK\x03\x04") or len(raw) > MAX_ZIP:
            return ""
        path = self._ask_save_path(safe_filename(name, DEFAULT_ZIP, (".zip",)))
        if not path:
            return ""
        Path(path).write_bytes(raw)
        return str(path)


    def save_file(self, name: str, data: str) -> dict:
        """Ask where to save, then write ``data`` (base64) as it is: a file a skill's script wrote, checked again by
        ``user_files.problem``. {"path", "error"}; both empty when cancelled. The place is always the student's choice, the
        suffix is not."""
        from app.core import user_files

        refused = {"path": "", "error": "Không lưu được tệp này."}
        if not isinstance(name, str) or not isinstance(data, str) or len(data) > user_files.MAX_FILE * 4 // 3 + 4 or self._ask_save_path is None:
            return refused
        try:
            raw = base64.b64decode(data, validate=True)
        except (binascii.Error, ValueError):
            return refused
        why, kind = user_files.problem(name, raw), user_files.suffix(name)
        if why:
            return {"path": "", "error": f"Không lưu được tệp này: {why}."}
        path = self._ask_save_path(safe_filename(name, "ket-qua" + kind, (kind,)))
        if not path:
            return {"path": "", "error": ""}
        if Path(path).suffix.lower() != kind:
            return {"path": "", "error": f"Chưa lưu: tên tệp phải có đuôi {kind}."}
        try:
            Path(path).write_bytes(raw)
        except OSError:
            log.warning("Desktop: could not write the chosen file", exc_info=True)
            return {"path": "", "error": "Chưa lưu được: tệp đang mở trong chương trình khác hoặc thư mục không cho ghi."}
        _mark_from_outside(path)
        return {"path": str(path), "error": ""}

    def save_backup(self) -> dict:
        """Ask where to save, then write the student's data there (app/core/backup.py). {"path", "error"}, as save_file."""
        from app.core import backup, paths

        path = self._ask_save_path(backup.export_name()) if paths.PACKAGED and self._ask_save_path else None
        if not path:
            return {"path": "", "error": ""}
        try:
            backup.write(Path(path))
        except OSError:
            log.warning("Desktop: could not write the copy of the data", exc_info=True)
            return {"path": "", "error": "Chưa lưu được: ổ đĩa đầy hoặc thư mục không cho ghi. Hãy chọn chỗ khác."}
        return {"path": str(path), "error": ""}


def _mark_from_outside(path: str) -> None:
    """Windows' own mark of a downloaded file: a stranger's script made it, so Excel opens it in Protected View."""
    try:
        with open(f"{path}:Zone.Identifier", "w", encoding="ascii") as mark:
            mark.write("[ZoneTransfer]\nZoneId=3\n")
    except OSError:
        pass  # a drive without such marks (FAT, some network shares)


FILE_KINDS = {".xlsx": "Tệp Excel (*.xlsx)", ".pdf": "Tệp PDF (*.pdf)", ".csv": "Tệp CSV (*.csv)"}


def _file_types(name: str) -> tuple[str, ...]:
    """The Save dialog's filter: the suggested file's own kind first."""
    lower = name.lower()
    if Path(lower).suffix in FILE_KINDS:
        return (FILE_KINDS[Path(lower).suffix],)
    kind = ("Tệp nén (*.zip)" if lower.endswith(".zip") else "Tệp lịch (*.ics)" if lower.endswith(".ics")
            else "Tệp văn bản (*.txt)")
    return (kind, "Tất cả tệp (*.*)")


def folder_dialog(window, come_forward: Callable[[], None]) -> Callable[[], str | None]:
    """The native folder dialog, as ``folder_picker`` expects it. The window comes to the front first: the student may
    have asked from a browser tab."""
    def ask() -> str | None:
        import webview

        come_forward()
        chosen = window.create_file_dialog(webview.FileDialog.FOLDER)
        if not chosen:
            return None
        return chosen if isinstance(chosen, str) else chosen[0]
    return ask


def save_dialog(window) -> Callable[[str], str | None]:
    """The native Save dialog of a pywebview window, as ``DesktopApi`` expects it."""
    def ask(name: str) -> str | None:
        import webview

        chosen = window.create_file_dialog(webview.FileDialog.SAVE, save_filename=name,
                                           file_types=_file_types(name))
        if not chosen:
            return None
        return chosen if isinstance(chosen, str) else chosen[0]
    return ask

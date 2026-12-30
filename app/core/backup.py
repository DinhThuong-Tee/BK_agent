"""What the student has in the app, in one ZIP: kept before every new version (``HOME/backups``, the last KEEP of them),
exported and put back on the page «Ứng dụng» (docs/data_retention.md).

In it: the conversations, calendar, study profile, notes, settings, own skills and MCP servers. Not in it: keys and
sign-ins, which Windows encrypts for this account and which are worth nothing elsewhere; browser profiles; what can be
downloaded again; logs.

Putting a copy back and deleting everything need every file closed. So they are only asked for here (``ask_for``) and done
when the app opens again, before anything else opens a file (``do_what_was_asked``, desktop/shell.py).
"""
from __future__ import annotations

import json
import logging
import re
import shutil
import sqlite3
import tempfile
import time
import zipfile
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path, PurePosixPath
from typing import Callable, Iterator

from app.core import paths
from app.core.clock import LOCAL_TZ
from app.core.files import put_in_place

logger = logging.getLogger(__name__)
FOLDER = paths.HOME / "backups"
ASKED = paths.HOME / "asked.json"
UPLOADED = FOLDER / "tu-tep.zip"  # one the student chose on the page, until the app opens again
NAME = "bk-agent-%Y-%m-%d-%H%M%S.zip"
KEEP = 3
MANIFEST = "bk-agent.json"
ROOTS = ("data", "user_skills", "user_mcp")
DOWNLOADED = {"ollama", "python-wasi", "tools"}  # folders of data/ that hold nothing of the student's
LEFT_OUT = DOWNLOADED | {"webview", "hust-browser", "hust-browser-msedge", "guest-browser", "wayfinding", "mcp_results",
                         "file-changes", "file-copies"}  # deleted files, for «Hoàn tác» on this computer, and edited copies not yet saved
OF_THIS_COMPUTER = {"opening.json", "updates.json", "ports.json", "desktop-state.json", "welcomed", "work-folder.json", "computer-files.json"}  # files of data/
SECRET = re.compile(r"\.bin$|-client\.json$|^client_secret_.*\.json$", re.IGNORECASE)
PASSING = re.compile(r"-journal$|-wal$|-shm$|\.part$|\.tmp$", re.IGNORECASE)
MAX_BYTES = 4 * 1024**3
WAIT = 15.0  # seconds a file may still be held by a browser window that is closing or by an antivirus


class Refused(ValueError):
    """Not a copy this app can put back; the message is for the student."""


@dataclass(frozen=True)
class Contents:
    made_at: datetime
    app: str
    why: str
    files: int


def belongs(name: PurePosixPath) -> bool:
    """Whether the file ``name``, from HOME, goes into a copy."""
    parts = name.parts
    if len(parts) < 2 or parts[0] not in ROOTS or ".." in parts or PASSING.search(name.name):
        return False
    return parts[0] != "data" or not (parts[1] in LEFT_OUT or len(parts) == 2 and (parts[1] in OF_THIS_COMPUTER or SECRET.search(parts[1])))


def _files() -> Iterator[Path]:
    for root in ROOTS:
        folder = paths.HOME / root
        for top in sorted(folder.iterdir()) if folder.is_dir() else []:
            if root == "data" and top.name in LEFT_OUT:
                continue  # thousands of files, none of them for a copy
            for path in [top] if top.is_file() else sorted(top.rglob("*")):
                if path.is_file() and belongs(PurePosixPath(path.relative_to(paths.HOME).as_posix())):
                    yield path


def export_name() -> str:
    return f"BK-Agent-{datetime.now(LOCAL_TZ):%Y-%m-%d}.zip"


def write(target: Path, why: str = "") -> None:
    """The app may go on working meanwhile: a database is copied through SQLite, as it was at one moment."""
    target.parent.mkdir(parents=True, exist_ok=True)
    partial = target.with_name(target.name + ".part")
    with tempfile.TemporaryDirectory() as spare, zipfile.ZipFile(partial, "w", zipfile.ZIP_DEFLATED, strict_timestamps=False) as package:
        count = 0
        for path in _files():
            source = path
            if path.suffix == ".sqlite3":
                source = Path(spare) / "copy.sqlite3"
                source.unlink(missing_ok=True)
                with closing(sqlite3.connect(path, timeout=15)) as live, closing(sqlite3.connect(source)) as copy:
                    live.backup(copy)
            try:
                package.write(source, path.relative_to(paths.HOME).as_posix())
                count += 1
            except FileNotFoundError:
                pass  # deleted since the list was made
        package.writestr(MANIFEST, json.dumps({"format": 1, "made_at": datetime.now(LOCAL_TZ).isoformat(timespec="seconds"),
                                               "app": paths.APP_VERSION or "", "why": why, "files": count}, ensure_ascii=False))
    put_in_place(partial, target)


def _made_at(copy: Path) -> datetime | None:
    try:
        return datetime.strptime(copy.name, NAME).replace(tzinfo=LOCAL_TZ)
    except ValueError:
        return None


def copies() -> list[Path]:
    """The ones kept by the app, newest first."""
    return sorted((path for path in FOLDER.iterdir() if _made_at(path)), reverse=True) if FOLDER.is_dir() else []


def keep_copy(why: str, needed: Path | None = None) -> Path:
    """``needed``: an older copy that stays although there are KEEP newer ones."""
    made_at = datetime.now(LOCAL_TZ)
    for newest in copies()[:1]:  # its name comes after the others, whatever the clock says
        made_at = max(made_at, _made_at(newest) + timedelta(seconds=1))
    target = FOLDER / made_at.strftime(NAME)
    write(target, why)
    for old in copies()[KEEP:]:
        if old != needed:
            old.unlink(missing_ok=True)
    return target


def look_into(archive: Path) -> Contents:
    """Refused unless every file in it is one a copy may hold."""
    try:
        with zipfile.ZipFile(archive) as package:
            told = json.loads(package.read(MANIFEST))
            entries = [entry for entry in package.infolist() if entry.filename != MANIFEST and not entry.is_dir()]
            if told["format"] != 1 or not all(belongs(PurePosixPath(entry.filename)) for entry in entries):
                raise ValueError
            if sum(entry.file_size for entry in entries) > MAX_BYTES:
                raise ValueError
            found = Contents(made_at=datetime.fromisoformat(told["made_at"]), app=str(told["app"]), why=str(told["why"]), files=len(entries))
    except (OSError, KeyError, TypeError, ValueError, zipfile.BadZipFile):
        raise Refused("Tệp này không phải bản sao lưu của BK-Agent, hoặc đã bị hỏng.") from None
    if paths.version_key(found.app) > paths.version_key(paths.APP_VERSION):
        raise Refused(f"Bản sao lưu này do BK-Agent {found.app} tạo, mới hơn bản đang dùng. Hãy cập nhật app trước.")
    return found


# --- what is done when the app opens again ----------------------------------------------------------------------------

def ask_for(what: str, archive: str = "") -> None:
    """``what``: "restore" (``archive``: a file name in FOLDER) or "erase"."""
    if not paths.PACKAGED:
        raise RuntimeError("the data folder of the app run from the repo is the repo")
    _note({"do": what, "archive": archive})


def _note(asked: dict) -> None:
    ASKED.parent.mkdir(parents=True, exist_ok=True)
    ASKED.write_text(json.dumps(asked), encoding="utf-8")


def do_what_was_asked() -> str:
    """Called before anything opens a file. What went wrong, for the student; "" when nothing did, or nothing was asked. Cut
    off in the middle (the computer went off), it is done again from the start at the next opening."""
    if not paths.PACKAGED:
        return ""
    try:
        asked = json.loads(ASKED.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        asked = {}
    trouble = ""
    try:
        if asked.get("do") == "erase":
            _erase()
        elif asked.get("do") == "restore":
            _restore(FOLDER / Path(str(asked.get("archive"))).name, asked)
    except Refused as error:
        trouble = str(error)
    except OSError:
        logger.exception("backup: %s not finished", asked.get("do"))
        trouble = "Chưa làm xong vì có tệp đang bị chương trình khác giữ. Khởi động lại máy rồi làm lại trong Cài đặt → Ứng dụng."
    ASKED.unlink(missing_ok=True)
    UPLOADED.unlink(missing_ok=True)
    return trouble


def _patiently(action: Callable[[], object], wait: float | None = None) -> None:
    deadline = time.monotonic() + (WAIT if wait is None else wait)
    while True:
        try:
            action()
            return
        except FileNotFoundError:
            return
        except OSError:
            if time.monotonic() >= deadline:
                raise
            time.sleep(0.2)


def _restore(archive: Path, asked: dict) -> None:
    """Unpacked first and only then put in place, so a bad archive or a full disk costs nothing. What was here is kept as a
    copy of its own, once: a second try would copy what the first one left half done."""
    found = look_into(archive)
    fresh = paths.HOME / ".restore"
    shutil.rmtree(fresh, ignore_errors=True)
    try:
        with zipfile.ZipFile(archive) as package:
            package.extractall(fresh, [entry for entry in package.namelist() if entry != MANIFEST])
        if not asked.get("kept"):
            keep_copy(f"trước khi khôi phục bản sao lưu ngày {found.made_at:%d/%m/%Y}", needed=archive)
            _note({**asked, "kept": True})
        for path in list(_files()):
            _patiently(path.unlink)
        for path in sorted(fresh.rglob("*")):
            if path.is_file():
                target = paths.HOME / path.relative_to(fresh)
                target.parent.mkdir(parents=True, exist_ok=True)
                put_in_place(path, target, WAIT)
    finally:
        shutil.rmtree(fresh, ignore_errors=True)
    logger.info("backup: %s files of %s put back", found.files, found.made_at)


def _erase() -> None:
    """Everything of the student's. Downloads stay (models, regulations, the installer): they say nothing about anybody."""
    for name in ("logs", "user_skills", "user_mcp", "backups"):
        _patiently(lambda folder=paths.HOME / name: shutil.rmtree(folder))
    data = paths.HOME / "data"
    for path in list(data.iterdir()) if data.is_dir() else []:
        if path.name not in DOWNLOADED | {"opening.json", "updates.json"}:
            _patiently(lambda path=path: shutil.rmtree(path) if path.is_dir() else path.unlink())


# --- how much there is --------------------------------------------------------------------------------------------------

def _bytes_in(path: Path) -> int:
    if path.is_file():
        return path.stat().st_size
    return sum(file.stat().st_size for file in path.rglob("*") if file.is_file()) if path.is_dir() else 0


def sizes() -> dict[str, int]:
    """Bytes under HOME by what they are for the student; ``other`` is the rest."""
    data = paths.HOME / "data"
    found = {
        "ollama": _bytes_in(data / "ollama"),
        "search_model": _bytes_in(paths.HOME / ".cache"),
        "browsers": sum(_bytes_in(data / name) for name in ("webview", "hust-browser", "hust-browser-msedge", "guest-browser")),
        "backups": _bytes_in(FOLDER),
        "updates": _bytes_in(paths.HOME / "updates") + _bytes_in(paths.HOME / "corpus"),
        "yours": sum(path.stat().st_size for path in _files()),
    }
    found["other"] = max(0, _bytes_in(paths.HOME) - sum(found.values()))
    return found

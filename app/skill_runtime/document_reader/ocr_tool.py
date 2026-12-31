"""The reading tool for a computer without one (scans and photos in Vietnamese): about 20 MB of Tesseract, fetched in the
background after the student presses «Tải công cụ đọc ảnh», never by itself (the installer does not carry it).

The ZIP is built by scripts/release/ocr_tool.py and uploaded by the owner to the release tagged ``cong-cu``; its size and
SHA-256 are pinned here, so no other file is ever unpacked. It goes to ``HOME/data/tools/Tesseract``
(mcp_servers/services/document_reader/ocr.py finds it there). ``WANTED`` says the student asked, so a download cut by
closing the app goes on when it opens again; «Tạm dừng» takes it away.
"""
from __future__ import annotations

import logging
import os
import shutil
import threading
import zipfile
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import download as downloads
from app.core.download import CANNOT_WRITE, MB, Failed, Paused, Remote
from app.core.files import put_in_place
from app.core.http_guard import require_local_json, require_loopback_origin, require_page_click
from mcp_servers.services.document_reader import ocr

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/ocr-tool", tags=["documents"])
NAME = "tesseract-5.5.3-vie.zip"
REMOTE = Remote(f"https://github.com/DinhThuong-Tee/BK_agent/releases/download/cong-cu/{NAME}", 19_959_820,
                "c50841454923a8988e2c1c76d277301b354e785babb6bbdea5f86c00a1b6a5ec")
UNPACKED_BYTES = 80 * MB
WANTED = "ocr.wanted"

_lock = threading.Lock()
_pause = threading.Event()
_job: dict = {"thread": None, "phase": None, "message": ""}  # phase None: nothing to tell but what is on this computer


class OcrTool(BaseModel):
    phase: Literal["missing", "downloading", "waiting", "checking", "ready", "failed"]
    message: str
    done_mb: int
    total_mb: int


def _folder():
    return ocr.TOOL_FOLDER.parent


def can_read() -> bool:
    """A Tesseract with Vietnamese is on this computer: this one, or the student's own."""
    executable = ocr._tesseract()
    return bool(executable) and "vie" in ocr.languages(executable)


def state() -> OcrTool:
    phase = _job["phase"] or ("ready" if can_read() else "missing")
    return OcrTool(phase=phase, message=_job["message"], done_mb=round(downloads.arrived(_folder() / NAME) / MB),
                   total_mb=round(REMOTE.size / MB))


def _tell(phase: str | None, message: str = "") -> None:
    _job.update(phase=phase, message=message)


def start() -> OcrTool:
    with _lock:
        if not (_job["thread"] and _job["thread"].is_alive()) and (_job["phase"] == "failed" or not can_read()):
            try:
                _folder().mkdir(parents=True, exist_ok=True)
                (_folder() / WANTED).touch()
            except OSError:
                logger.exception("ocr tool: cannot write")
                _tell("failed", CANNOT_WRITE)
                return state()
            _pause.clear()
            _tell("downloading")
            _job["thread"] = threading.Thread(target=_run, name="ocr-tool", daemon=True)
            _job["thread"].start()
    return state()


def pause() -> OcrTool:
    """What has arrived is kept for the next press."""
    _pause.set()
    (_folder() / WANTED).unlink(missing_ok=True)
    if _job["thread"]:
        _job["thread"].join(timeout=5)
    return state()


def running() -> bool:
    """A download goes on."""
    return bool(_job["thread"] and _job["thread"].is_alive())


def on_startup() -> None:
    if (_folder() / WANTED).is_file():
        start()


def _unpack(archive) -> None:
    """The folder gets its name only when all of it is there."""
    partial = _folder() / ".Tesseract.partial"
    shutil.rmtree(partial, ignore_errors=True)
    with zipfile.ZipFile(archive) as package:
        package.extractall(partial)
    shutil.rmtree(ocr.TOOL_FOLDER, ignore_errors=True)
    put_in_place(partial, ocr.TOOL_FOLDER)


def _run() -> None:
    try:
        archive = _folder() / NAME
        downloads.check_room(_folder(), REMOTE.size - downloads.arrived(archive) + UNPACKED_BYTES)
        downloads.fetch(REMOTE, archive, _pause, _tell)
        _tell("checking")
        _unpack(archive)
        archive.unlink(missing_ok=True)
        (_folder() / WANTED).unlink(missing_ok=True)
        ocr.languages.cache_clear()
        if not can_read():
            raise Failed("Đã tải xong nhưng công cụ không chạy được trên máy này (phần mềm diệt virus có thể đã chặn).")
        _tell(None)
    except Paused:
        _tell(None)
    except Failed as error:
        _tell("failed", str(error))
    except OSError:
        logger.exception("ocr tool: cannot write")
        _tell("failed", CANNOT_WRITE)
    except Exception:  # noqa: BLE001 - logged; the page gets a plain message
        logger.exception("ocr tool: download failed")
        _tell("failed", "Tải chưa xong do lỗi không mong muốn. Thử lại; phần đã tải được giữ nguyên.")


@router.get("", dependencies=[Depends(require_loopback_origin)])
def ocr_tool() -> OcrTool:
    return state()


@router.post("/download", dependencies=[Depends(require_page_click)])
def download() -> OcrTool:
    if os.name != "nt":
        return state()
    return start()


@router.post("/pause", dependencies=[Depends(require_local_json)])
def pause_download() -> OcrTool:
    return pause()

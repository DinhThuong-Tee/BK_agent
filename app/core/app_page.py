"""The page «Ứng dụng» of Cài đặt (web/src/pages/AppPage.tsx): new versions (app/core/updates/), the student's data in one file
(app/core/backup.py) and opening the app again, which is when newer regulations, a copy put back or a deletion take effect.

Only the packaged app does any of it. Run from the repo the data folder is the repo itself, so ``here`` is False and every
change is refused.
"""
from __future__ import annotations

import shutil
import tempfile
import threading
from datetime import datetime
from pathlib import Path

from fastapi import APIRouter, Depends, HTTPException, Request
from fastapi.responses import FileResponse
from pydantic import BaseModel, ConfigDict
from starlette.background import BackgroundTask
from starlette.concurrency import run_in_threadpool

from app.core import backup, desktop_events, paths
from app.core.chat import api as chat_api
from app.core.download import MB, Failed
from app.core.http_guard import require_local_json, require_loopback_origin, require_page_click
from app.core.mcp import approvals
from app.core.updates import service as updates

router = APIRouter(tags=["app"])
ANSWER_FIRST = 0.5  # seconds before the app closes, so that the page has its answer
MAX_UPLOAD = 2_000 * MB


def _installed() -> None:
    if not paths.PACKAGED:
        raise HTTPException(409, "Phần này chỉ có ở bản BK-Agent đã cài. Bản chạy từ mã nguồn để dữ liệu ngay trong thư mục mã nguồn.")


def _nothing_runs() -> None:
    _installed()
    if chat_api.RUNNING:
        raise HTTPException(409, "App đang trả lời một câu. Chờ xong hoặc bấm Dừng, rồi thử lại.")
    if approvals.waiting():
        raise HTTPException(409, "Đang có việc chờ bạn duyệt trong app. Duyệt hoặc hủy việc đó rồi thử lại.")


# --- new versions -----------------------------------------------------------------------------------------------------

class Auto(BaseModel):
    model_config = ConfigDict(extra="forbid")
    auto: bool


@router.get("/v1/updates", dependencies=[Depends(require_loopback_origin)])
def get_updates() -> updates.Updates:
    return updates.state()


@router.put("/v1/updates", dependencies=[Depends(require_local_json)])
def set_auto_updates(change: Auto) -> updates.Updates:
    _installed()
    updates.set_auto(change.auto)
    return updates.state()


@router.post("/v1/updates/check", dependencies=[Depends(require_local_json)])
def check_for_updates() -> updates.Updates:
    _installed()
    updates.look()
    return updates.state()


@router.post("/v1/updates/install", dependencies=[Depends(require_page_click)])
def install_update() -> updates.Updates:
    _nothing_runs()
    try:
        updates.install()
    except Failed as error:
        raise HTTPException(409, str(error)) from None
    return updates.state()


# --- opening the app again --------------------------------------------------------------------------------------------

def _reopen() -> None:
    if not desktop_events.can_reopen():
        raise HTTPException(409, "BK-Agent không chạy dưới dạng app trên máy này nên không tự mở lại được.")
    threading.Timer(ANSWER_FIRST, desktop_events.reopen).start()


@router.post("/v1/app/reopen", dependencies=[Depends(require_page_click)], status_code=202)
def reopen_app() -> None:
    _nothing_runs()
    _reopen()


# --- the student's data -----------------------------------------------------------------------------------------------

class Copy(BaseModel):
    name: str
    made_at: datetime
    app: str  # the version that made it
    why: str
    files: int
    mb: float


class Data(BaseModel):
    here: bool
    folder: str
    mb: dict[str, float]  # backup.sizes
    copies: list[Copy]


class ChosenCopy(BaseModel):
    model_config = ConfigDict(extra="forbid")
    name: str


def _mb(size: int) -> float:
    return round(size / MB, 1)


def _look_into(copy: Path) -> Copy:
    found = backup.look_into(copy)
    return Copy(name=copy.name, made_at=found.made_at, app=found.app, why=found.why, files=found.files, mb=_mb(copy.stat().st_size))


@router.get("/v1/data", dependencies=[Depends(require_loopback_origin)])
def get_data() -> Data:
    if not paths.PACKAGED:
        return Data(here=False, folder=str(paths.HOME), mb={}, copies=[])
    copies = []
    for copy in backup.copies():
        try:
            copies.append(_look_into(copy))
        except (backup.Refused, OSError):
            continue  # nothing to offer
    return Data(here=True, folder=str(paths.HOME), mb={name: _mb(size) for name, size in backup.sizes().items()}, copies=copies)


@router.get("/v1/data/export", dependencies=[Depends(require_loopback_origin)], response_class=FileResponse)
def export_data() -> FileResponse:
    """For a browser tab, which saves it like any download; the window asks where to (desktop/bridge.py save_backup)."""
    _installed()
    folder = Path(tempfile.mkdtemp(prefix="bk-agent-"))
    name = backup.export_name()
    try:
        backup.write(folder / name)
    except BaseException:
        shutil.rmtree(folder, ignore_errors=True)
        raise
    return FileResponse(folder / name, media_type="application/zip", filename=name, background=BackgroundTask(shutil.rmtree, folder, ignore_errors=True))


@router.post("/v1/data/upload", dependencies=[Depends(require_loopback_origin)])
async def upload_copy(request: Request) -> Copy:
    """A file the student exported before: looked into here, put back only by ``restore_data``."""
    _installed()
    if request.headers.get("content-type", "").split(";")[0].strip() != "application/zip" or not request.headers.get("origin"):
        raise HTTPException(415, "Hãy chọn tệp ZIP mà BK-Agent đã xuất.")
    backup.FOLDER.mkdir(parents=True, exist_ok=True)
    size = 0
    try:
        with backup.UPLOADED.open("wb") as out:
            async for chunk in request.stream():
                size += len(chunk)
                if size > MAX_UPLOAD:
                    raise HTTPException(413, "Tệp này quá lớn, không phải bản sao lưu của BK-Agent.")
                out.write(chunk)
        return await run_in_threadpool(_look_into, backup.UPLOADED)
    except backup.Refused as error:
        backup.UPLOADED.unlink(missing_ok=True)
        raise HTTPException(422, str(error)) from None
    except OSError:
        backup.UPLOADED.unlink(missing_ok=True)
        raise HTTPException(507, "Không đủ chỗ trên ổ đĩa để đọc tệp này.") from None
    except HTTPException:
        backup.UPLOADED.unlink(missing_ok=True)
        raise


@router.post("/v1/data/restore", dependencies=[Depends(require_page_click)], status_code=202)
def restore_data(chosen: ChosenCopy) -> None:
    _nothing_runs()
    if chosen.name not in {copy.name for copy in (*backup.copies(), backup.UPLOADED)}:
        raise HTTPException(404, "Không còn bản sao lưu này.")
    try:
        backup.look_into(backup.FOLDER / chosen.name)
    except backup.Refused as error:
        raise HTTPException(422, str(error)) from None
    _reopen()
    backup.ask_for("restore", chosen.name)


@router.post("/v1/data/erase", dependencies=[Depends(require_page_click)], status_code=202)
def erase_data() -> None:
    _nothing_runs()
    _reopen()
    backup.ask_for("erase")

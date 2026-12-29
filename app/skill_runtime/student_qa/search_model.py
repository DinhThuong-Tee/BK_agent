"""The search model (E5) for an app that came without it (docs/packaging_plan.md 8d): 487 MB, fetched in the background
after the student presses «Tải về», never by itself. Until it is there a question is searched by its words alone (BM25).

The two files come from the pinned revision on Hugging Face and are used only when their SHA-256 is the pinned one. What has
arrived stays as ``.part``: a lost connection is tried again until it comes back, from where it stopped. ``WANTED`` says the
student asked for it, so a download cut by closing the app goes on when it opens again; «Tạm dừng» takes it away.
"""
from __future__ import annotations

import hashlib
import logging
import shutil
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core.files import put_in_place
from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.settings import settings
from app.skill_runtime.student_qa import runtime_service
from app.skill_runtime.student_qa.regulations.embedding_model import MODEL_REVISION, MODEL_SHA256

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/search-model", tags=["retrieval"])
SOURCE = f"https://huggingface.co/intfloat/multilingual-e5-small/resolve/{MODEL_REVISION}/onnx"
FILES = {  # name: (bytes, SHA-256)
    "tokenizer.json": (17_082_730, "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39"),
    "model.onnx": (470_268_510, MODEL_SHA256),
}
WANTED = "download.wanted"
WAITS = (5, 15, 30, 60)  # seconds between tries without a new byte; the last one for as long as it takes
SPARE_BYTES = 200 * 1024**2
MB = 1_000_000
CANNOT_WRITE = "Không ghi được tệp vào thư mục dữ liệu của app. Kiểm tra ổ đĩa rồi thử lại."

_lock = threading.Lock()
_pause = threading.Event()
_job: dict = {"thread": None, "phase": None, "message": ""}  # phase None: nothing to tell but what the folder holds


class Failed(RuntimeError):
    """Trying again by itself would not help; the message is for the student."""


class Paused(Exception):
    """«Tạm dừng»."""


class SearchModel(BaseModel):
    phase: Literal["missing", "downloading", "waiting", "checking", "ready", "failed"]
    message: str
    done_mb: int
    total_mb: int


def _folder() -> Path:
    return settings.embedding_model_dir


def _size(path: Path) -> int:
    try:
        return path.stat().st_size
    except OSError:
        return 0


def _arrived(name: str) -> int:
    return _size(_folder() / name) or _size(_folder() / f"{name}.part")


def _in_place() -> bool:
    return all(_size(_folder() / name) == size for name, (size, _) in FILES.items())


def state() -> SearchModel:
    phase, message = _job["phase"], _job["message"]
    if phase is None:
        phase = "ready" if _in_place() else "missing"
    return SearchModel(phase=phase, message=message, done_mb=round(sum(map(_arrived, FILES)) / MB),
                       total_mb=round(sum(size for size, _ in FILES.values()) / MB))


def _tell(phase: str | None, message: str = "") -> None:
    _job.update(phase=phase, message=message)


def start() -> SearchModel:
    """Both files there and yet "failed": only opening them went wrong, and pressing again opens them again."""
    with _lock:
        if not (_job["thread"] and _job["thread"].is_alive()) and (_job["phase"] == "failed" or not _in_place()):
            try:
                _folder().mkdir(parents=True, exist_ok=True)
                (_folder() / WANTED).touch()
            except OSError:
                logger.exception("search model: cannot write")
                _tell("failed", CANNOT_WRITE)
                return state()
            _pause.clear()
            _tell("downloading")
            _job["thread"] = threading.Thread(target=_run, name="search-model", daemon=True)
            _job["thread"].start()
    return state()


def pause() -> SearchModel:
    """What has arrived is kept for «Tải tiếp»."""
    _pause.set()
    (_folder() / WANTED).unlink(missing_ok=True)
    if _job["thread"]:
        _job["thread"].join(timeout=5)
    return state()


def on_startup() -> None:
    if (_folder() / WANTED).is_file():
        start()


def _run() -> None:
    try:
        missing = sum(size for size, _ in FILES.values()) - sum(map(_arrived, FILES))
        free = shutil.disk_usage(_folder()).free
        if missing and free < missing + SPARE_BYTES:
            raise Failed(f"Ổ đĩa chỉ còn {free / MB:,.0f} MB, cần ít nhất {(missing + SPARE_BYTES) / MB:,.0f} MB. Dọn bớt rồi thử lại.".replace(",", "."))
        for name in FILES:
            _fetch(name)
        (_folder() / WANTED).unlink(missing_ok=True)
        _tell("checking")
        if not runtime_service.service.retriever.reload():
            raise Failed("Đã tải xong nhưng chưa mở được mô hình. Thử lại hoặc mở lại app; nếu vẫn vậy thì gửi tệp logs/app.log cho người hỗ trợ.")
        _tell(None)
    except Paused:
        _tell(None)
    except Failed as error:
        _tell("failed", str(error))
    except OSError:
        logger.exception("search model: cannot write")
        _tell("failed", CANNOT_WRITE)
    except Exception:  # noqa: BLE001 - logged; the page gets a plain message
        logger.exception("search model: download failed")
        _tell("failed", "Tải chưa xong do lỗi không mong muốn. Thử lại; phần đã tải được giữ nguyên.")


def _fetch(name: str) -> None:
    import httpx  # not needed to open the app

    size, digest = FILES[name]
    target, part = _folder() / name, _folder() / f"{name}.part"
    if _size(target) == size:
        return
    tries = broken = 0
    while True:
        have = _size(part)
        if have < size:
            try:
                _receive(name, part, have)
            except httpx.HTTPError as error:
                tries = 0 if _size(part) > have else tries + 1
                seconds = WAITS[min(tries, len(WAITS) - 1)]
                logger.warning("search model: %s at %s bytes (%s); next try in %s s", name, _size(part), type(error).__name__, seconds)
                _tell("waiting", "Chưa kết nối được tới nơi tải (mất mạng, hoặc Wi-Fi cần đăng nhập). Có mạng lại là app tự tải tiếp.")
                if _pause.wait(seconds):
                    raise Paused from None
                continue
        with part.open("rb") as stream:
            found = hashlib.file_digest(stream, "sha256").hexdigest()
        if found == digest:
            put_in_place(part, target)
            return
        part.unlink()
        broken += 1
        if broken == 2:
            raise Failed("Tệp tải về hai lần đều sai nội dung, có thể mạng này đã sửa nó. Hãy thử lại bằng mạng khác.")


def _receive(name: str, part: Path, have: int) -> None:
    """Append what is missing to ``part``; httpx.HTTPError when it may pass by itself."""
    import httpx

    size = FILES[name][0]
    headers = {"Accept-Encoding": "identity", "User-Agent": "BK-Agent", **({"Range": f"bytes={have}-"} if have else {})}
    with httpx.stream("GET", f"{SOURCE}/{name}", headers=headers, follow_redirects=True, timeout=30) as response:
        whole = response.status_code == 200 and response.headers.get("content-length") == str(size)
        rest = response.status_code == 206 and response.headers.get("content-range") == f"bytes {have}-{size - 1}/{size}"
        if response.status_code in (404, 410):
            raise Failed("Nơi tải không còn tệp này. Hãy cập nhật BK-Agent rồi thử lại.")
        if not (whole or rest):  # too many requests, a server error, the sign-in page of a Wi-Fi network
            raise httpx.HTTPError(f"answered {response.status_code}")
        _tell("downloading")
        with part.open("ab" if rest else "wb") as output:
            for chunk in response.iter_raw():  # as it comes: gathered into bigger pieces, a cut line would lose the last one
                output.write(chunk)
                if _pause.is_set():
                    raise Paused


@router.get("", dependencies=[Depends(require_loopback_origin)])
def search_model() -> SearchModel:
    return state()


@router.post("/download", dependencies=[Depends(require_local_json)])
def download() -> SearchModel:
    return start()


@router.post("/pause", dependencies=[Depends(require_local_json)])
def pause_download() -> SearchModel:
    return pause()

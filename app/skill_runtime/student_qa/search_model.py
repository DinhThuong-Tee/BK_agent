"""The search model (E5) for an app that came without it (docs/packaging_plan.md 8d): 487 MB, fetched in the background
after the student presses «Tải về», never by itself. Until it is there a question is searched by its words alone (BM25).

The two files come from the pinned revision on Hugging Face (app/core/download.py: checked, from where it stopped).
``WANTED`` says the student asked for them, so a download cut by closing the app goes on when it opens again; «Tạm dừng»
takes it away.
"""
from __future__ import annotations

import logging
import threading
from pathlib import Path
from typing import Literal

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import download as downloads
from app.core.download import CANNOT_WRITE, MB, Failed, Paused, Remote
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

_lock = threading.Lock()
_pause = threading.Event()
_job: dict = {"thread": None, "phase": None, "message": ""}  # phase None: nothing to tell but what the folder holds


class SearchModel(BaseModel):
    phase: Literal["missing", "downloading", "waiting", "checking", "ready", "failed"]
    message: str
    done_mb: int
    total_mb: int


def _folder() -> Path:
    return settings.embedding_model_dir


def _arrived() -> int:
    return sum(downloads.arrived(_folder() / name) for name in FILES)


def _in_place() -> bool:
    return all(downloads.size_of(_folder() / name) == size for name, (size, _) in FILES.items())


def state() -> SearchModel:
    phase, message = _job["phase"], _job["message"]
    if phase is None:
        phase = "ready" if _in_place() else "missing"
    return SearchModel(phase=phase, message=message, done_mb=round(_arrived() / MB),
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


def running() -> bool:
    """A download goes on."""
    return bool(_job["thread"] and _job["thread"].is_alive())


def on_startup() -> None:
    if (_folder() / WANTED).is_file():
        start()


def _run() -> None:
    try:
        downloads.check_room(_folder(), sum(size for size, _ in FILES.values()) - _arrived())
        for name, (size, digest) in FILES.items():
            downloads.fetch(Remote(f"{SOURCE}/{name}", size, digest), _folder() / name, _pause, _tell)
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


@router.get("", dependencies=[Depends(require_loopback_origin)])
def search_model() -> SearchModel:
    return state()


@router.post("/download", dependencies=[Depends(require_local_json)])
def download() -> SearchModel:
    return start()


@router.post("/pause", dependencies=[Depends(require_local_json)])
def pause_download() -> SearchModel:
    return pause()

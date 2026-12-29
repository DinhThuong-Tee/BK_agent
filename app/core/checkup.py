"""«Kiểm tra máy» on the page «Ứng dụng»: each part the app needs, whether it works now, and what the student can do about it there.

Everything is looked at on this computer. The model is not asked anything, which could cost money: its own page has «Thử».
"""
from __future__ import annotations

import logging
import shutil
from datetime import date
from typing import Callable, Literal

from fastapi import APIRouter, Depends, HTTPException
from fastapi.responses import PlainTextResponse
from pydantic import BaseModel

from app.core import address, diagnostics, paths
from app.core.http_guard import require_loopback_origin, require_page_click
from app.core.mcp import server_link
from app.core.models import router as models
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.student_qa import search_model

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/checkup", tags=["app"])
GB = 1_000_000_000
OLD_DAYS = 200  # more than a semester without a new corpus
LOW, FULL = 3 * GB, 1 * GB  # free disk: room for a new version and its download; hardly any
State = Literal["ok", "off", "warn", "bad"]  # off: the student has not set it up, and the app works without


class Fix(BaseModel):
    """A page to go to (``href``), or a button that ``POST /v1/checkup/<part>`` answers."""
    label: str
    href: str | None = None


class Part(BaseModel):
    id: str
    name: str
    state: State
    text: str
    fix: Fix | None = None


def _model() -> tuple[State, str, Fix | None]:
    page = Fix(label="Mở trang Model", href="/settings/models")
    ready = models.readiness()
    if ready["ready"]:
        name = models.summary()["agent"] if ready["router"] else None
        return "ok", f"Trả lời bằng {name}." if name else "Đã có model.", None
    if ready["default_is_ollama"]:
        state = (ready["ollama"] or {}).get("state")
        return "bad", {"no_model": "Ollama đang chạy nhưng chưa có model nào.", "not_running": "Ollama đã cài nhưng chưa chạy."}.get(
            state, "Ollama chưa được cài."), page
    return "bad", "Chưa có model nào dùng được nên app chưa trả lời được câu hỏi.", page


def _tools() -> tuple[State, str, Fix | None]:
    again = Fix(label="Mở lại")
    ready = server_link.readiness()
    if ready is None:
        return "bad", "Phần tra cứu lịch, điểm và quy chế của agent không chạy.", again
    left_out = len(ready.get("rejected") or ())
    if left_out or not ready.get("ready"):
        return "warn", f"Đang chạy nhưng {left_out} công cụ không nạp được." if left_out else "Đang chạy nhưng chưa sẵn sàng.", again
    return "ok", f"{len(ready.get('tools') or ())} công cụ đang chạy.", None


def _search() -> tuple[State, str, Fix | None]:
    now = search_model.state()
    page = Fix(label="Tải")
    if now.phase == "ready":
        return "ok", "Tìm quy chế theo cả từ khóa và ý nghĩa.", None
    if now.phase in ("downloading", "waiting", "checking"):
        return "warn", f"Đang tải mô hình tìm kiếm: {now.done_mb}/{now.total_mb} MB. {now.message}".strip(), None
    if now.phase == "failed":
        return "bad", now.message, Fix(label="Thử lại")
    return "off", f"Chỉ tìm quy chế theo từ khóa. Tải thêm mô hình ({now.total_mb} MB) thì tìm được cả theo ý nghĩa.", page


def _regulations() -> tuple[State, str, Fix | None]:
    sources = sum(1 for _ in (paths.CORPUS / "data" / "corpus_sources").glob("*/meta.json"))
    if not sources or not any((paths.CORPUS / "input").glob("*.md")):
        return "bad", "Không thấy kho quy chế. Cài lại BK-Agent, dữ liệu của bạn vẫn còn.", None
    try:
        made = date(*map(int, (paths.CORPUS_VERSION or "").split(".")))
    except (TypeError, ValueError):  # run from the repo: the texts as they are in the tree
        return "ok", f"Tra từ {sources} nguồn.", None
    text = f"Tra từ {sources} nguồn, gói ngày {made:%d/%m/%Y}."
    if (date.today() - made).days > OLD_DAYS:
        return "warn", f"{text} Gói đã lâu chưa có bản mới: việc quan trọng thì đối chiếu lại trên trang của Trường.", None
    return "ok", text, None


def _google() -> tuple[State, str, Fix | None]:
    page = Fix(label="Mở Trình kết nối", href="/connections")
    now = google_calendar.status()
    if now["connected"]:
        return "ok", "Đã nối: app nhắc lịch qua Google Calendar.", None
    if now["expired"]:
        return "bad", "Phiên đăng nhập đã hết hạn nên lịch không được nhắc. Hãy nối lại.", page
    return "off", "Chưa nối nên app không nhắc lịch được trên điện thoại.", page


def _disk() -> tuple[State, str, Fix | None]:
    free = shutil.disk_usage(paths.HOME).free
    text = f"Còn {free / GB:.1f} GB trống.".replace(".", ",", 1)
    if free < FULL:
        return "bad", f"{text} App có thể không lưu được dữ liệu; hãy dọn bớt ổ đĩa.", None
    return ("warn", f"{text} Bản mới có thể không tải được.", None) if free < LOW else ("ok", text, None)


def _address() -> tuple[State, str, Fix | None]:
    return "ok", f"App ở {address.app_url()}, công cụ của agent ở {address.mcp_url()}.", None


PARTS: dict[str, tuple[str, Callable[[], tuple[State, str, Fix | None]]]] = {
    "model": ("Model AI", _model), "tools": ("Công cụ của agent", _tools), "search": ("Mô hình tìm quy chế", _search),
    "regulations": ("Kho quy chế", _regulations), "google": ("Google Calendar", _google), "disk": ("Ổ đĩa", _disk),
    "address": ("Địa chỉ trên máy", _address)}
FIXES: dict[str, Callable[[], object]] = {"tools": server_link.restart, "search": search_model.start}


def look(part: str) -> Part:
    name, check = PARTS[part]
    try:
        state, text, fix = check()
    except Exception:  # noqa: BLE001 - one part that cannot be looked at must not hide the others
        logger.exception("checkup: %s", part)
        state, text, fix = "bad", "Không kiểm tra được phần này. Mở lại app; nếu vẫn vậy, gửi gói chẩn đoán cho người hỗ trợ.", None
    return Part(id=part, name=name, state=state, text=text, fix=fix)


@router.get("", dependencies=[Depends(require_loopback_origin)])
def check_this_computer() -> list[Part]:
    return [look(part) for part in PARTS]


@router.get("/report", dependencies=[Depends(require_loopback_origin)], response_class=PlainTextResponse)
def diagnostic_report() -> PlainTextResponse:
    """The student reads it on the page before saving it."""
    text = diagnostics.report((part.name, part.state, part.text) for part in check_this_computer())
    return PlainTextResponse(text, headers={"Content-Disposition": f'inline; filename="{diagnostics.file_name()}"'})


@router.post("/{part}", dependencies=[Depends(require_page_click)])
def fix_part(part: str) -> Part:
    if part not in FIXES:
        raise HTTPException(404, "Phần này không có nút sửa.")
    FIXES[part]()
    return look(part)

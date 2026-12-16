"""Dọn ảnh dẫn đường trong data/wayfinding/out/ (``render.OUT``).

Ảnh bị xóa khi lâu hơn ``settings.wayfinding_image_max_days`` ngày không được mở (giờ sửa của tệp, đặt lại mỗi lần
ảnh được vẽ lại hay được trang tải: ``render.mark_used``), và, ảnh cũ nhất trước, khi thư mục vượt
``settings.wayfinding_image_max_mb`` MB. Không bao giờ xóa: ảnh mà một câu trả lời trong 24 giờ qua còn trỏ tới
(``/v1/wayfinding/image/<id>`` trong receipt của chat), ảnh nền để ghim (``render.basemap_id``), ảnh vừa vẽ trong
10 phút (lượt đang chạy, receipt chưa lưu). Không đọc được kho chat thì lần đó không xóa gì. Ảnh được giữ vì tin
nhắn vẫn tính vào dung lượng, nên thư mục có thể tạm vượt M MB.

Chạy lúc app khởi động và mỗi giờ, trong worker nền có sẵn của nhắc lịch (``app/main.py`` gắn ``run_due`` vào
``telegram_calendar.add_background_job``; lượt đầu của worker chạy ngay khi app mở).
"""
from __future__ import annotations

import logging
import re
import threading
import time

from app import chat_store
from app.core.settings import settings
from mcp_servers.services.wayfinding import render

logger = logging.getLogger(__name__)

EVERY_SECONDS = 3600
REFERENCE_SECONDS = 24 * 3600
FRESH_SECONDS = 600
TMP_SECONDS = 3600  # tệp .tmp của một lần lưu bị ngắt
REFERENCE = re.compile(r"/v1/wayfinding/image/([0-9a-f]{20})")

_last_run: float | None = None
_lock = threading.Lock()


def referenced_images(now: float) -> set[str] | None:
    """Id ảnh mà câu trả lời của các yêu cầu trong 24 giờ qua trỏ tới; None nếu không đọc được kho chat."""
    try:
        responses = chat_store.responses_since(now - REFERENCE_SECONDS)
    except Exception:
        logger.warning("wayfinding: could not read recent chat answers; no image removed this time", exc_info=True)
        return None
    return {image for text in responses for image in REFERENCE.findall(text or "")}


def cleanup(now: float | None = None, max_days: int | None = None, max_mb: int | None = None) -> int:
    """Một lần dọn; trả về số ảnh đã xóa."""
    now = time.time() if now is None else now
    max_days = settings.wayfinding_image_max_days if max_days is None else max_days
    max_mb = settings.wayfinding_image_max_mb if max_mb is None else max_mb
    keep = referenced_images(now)
    if keep is None:
        return 0
    try:
        keep.add(render.basemap_id())
    except Exception:  # không đọc được ranh giới phường: không có ảnh nền nào để giữ
        pass
    files = []
    try:
        for path in render.OUT.glob("*.png"):
            if render.IMAGE_ID.match(path.stem):
                try:
                    stat = path.stat()
                except OSError:
                    continue
                files.append((stat.st_mtime, stat.st_size, path))
    except OSError:
        return 0
    files.sort(key=lambda item: item[0])  # ảnh lâu không dùng nhất trước
    total = sum(size for _, size, _ in files)
    limit = max_mb * 1024 * 1024
    removed = 0
    for mtime, size, path in files:
        if path.stem in keep or now - mtime < FRESH_SECONDS:
            continue
        if now - mtime > max_days * 86400 or total > limit:
            try:
                path.unlink()
            except OSError:  # đang được đọc hay đã bị xóa: để lần sau
                continue
            total -= size
            removed += 1
    _remove_stale_tmp(now)
    if removed:
        logger.info("wayfinding: removed %s route images", removed)
    return removed


def _remove_stale_tmp(now: float) -> None:
    try:
        for path in render.OUT.glob("*.tmp"):
            try:
                if now - path.stat().st_mtime > TMP_SECONDS:
                    path.unlink()
            except OSError:
                pass
    except OSError:
        pass


def run_due(now: float | None = None) -> int:
    """Việc nền: dọn ở lần gọi đầu (lúc app khởi động) rồi mỗi ``EVERY_SECONDS``; gọi giữa chừng thì không làm gì."""
    global _last_run
    now = time.time() if now is None else now
    with _lock:
        if _last_run is not None and now - _last_run < EVERY_SECONDS:
            return 0
        _last_run = now
    return cleanup(now)

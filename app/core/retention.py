"""Giới hạn và dọn những gì app ghi vào data/ và logs/ mà có thể phình theo thời gian (docs/data_retention.md).

Một việc nền mỗi giờ (``run_due``, gắn vào worker của nhắc lịch ở ``app/main.py`` như dọn ảnh dẫn đường):

- ``logs/query.log``: GraphRAG (tiến trình con) ghi nối mà không bao giờ xoay vòng; quá ``LOG_BYTES`` thì đổi thành
  ``query.log.1`` … ``.3`` (``rotate_if_large``, cũng chạy lúc khởi động trong ``run_local.configure_logging``).
  ``logs/app.log`` và ``logs/skills.log`` đã do ``RotatingFileHandler`` giữ trần, không làm gì ở đây.
- Chữ của tệp đính kèm (OCR ảnh, tệp văn bản) trong kho chat hết hạn sau một giờ; dòng hết hạn bị xóa ở đây thay vì
  chờ lần tải tệp kế tiếp (``chat_store.purge_attachments``).
- Bản sửa của tệp trên máy (``file_copies.cleanup``) và những gì giữ để hoàn tác lần chuyển, xóa tệp
  (``file_changes.cleanup``): quá 30 ngày hoặc quá 50 bản, 50 lần.
- Thư mục tạm bị bỏ lại khi app tắt giữa chừng, cũ hơn ``STAGING_SECONDS``: lần cài ``data/ollama/.install-*`` (Ollama)
  và ``data/python-wasi/python-wasi-*`` (runtime sandbox); cửa sổ cổng trường mở cho agent ngoài
  ``data/guest-browser/guest-*`` (guest_portal.py tự xóa khi đọc xong).

Không bao giờ đụng hồ sơ học tập, lịch, khóa, token, cài đặt hay lịch sử chat: module chỉ biết các đường ở trên.
Mỗi bước lỗi thì ghi log và bỏ qua; không bước nào làm app dừng.
"""
from __future__ import annotations

import logging
import shutil
import threading
import time
from pathlib import Path

from app.core.paths import HOME

logger = logging.getLogger(__name__)

DATA_DIR = HOME / "data"
LOG_DIR = HOME / "logs"
LOG_BYTES = 2_000_000
LOG_BACKUPS = 3
EVERY_SECONDS = 3600
STAGING_SECONDS = 24 * 3600  # một lần cài thật không kéo dài một ngày
# (thư mục trong data/, mẫu tên) của thư mục tạm mà ollama.install / sandbox.ensure_runtime xóa khi xong.
STAGING = (("ollama", ".install-*"), ("python-wasi", "python-wasi-*"), ("guest-browser", "guest-*"))

_last_run: float | None = None
_lock = threading.Lock()


def rotate_if_large(path: Path, limit: int = LOG_BYTES, backups: int = LOG_BACKUPS) -> bool:
    """Xoay vòng một log mà thư viện khác ghi nối (query.log của GraphRAG) khi nó vượt ``limit`` byte; trả về đã xoay.

    Tệp đang bị khóa (GraphRAG đang ghi) hay không có thì không làm gì; lần sau thử lại."""
    try:
        if not path.is_file() or path.stat().st_size <= limit:
            return False
        for index in range(backups - 1, 0, -1):
            older = path.with_name(f"{path.name}.{index}")
            if older.exists():
                older.replace(path.with_name(f"{path.name}.{index + 1}"))
        path.replace(path.with_name(f"{path.name}.1"))
        return True
    except OSError:
        return False  # log bị khóa hay đã mất không được làm app ngừng khởi động


def remove_stale_staging(now: float, data_dir: Path | None = None) -> int:
    """Xóa thư mục tạm của lần cài bị ngắt (``STAGING``) cũ hơn ``STAGING_SECONDS``; trả về số thư mục đã xóa."""
    data_dir = DATA_DIR if data_dir is None else data_dir  # đọc lúc gọi: test trỏ DATA_DIR sang thư mục tạm
    removed = 0
    for folder, pattern in STAGING:
        try:
            candidates = list((data_dir / folder).glob(pattern))
        except OSError:
            continue
        for path in candidates:
            try:
                if not path.is_dir() or now - path.stat().st_mtime <= STAGING_SECONDS:
                    continue
                shutil.rmtree(path)
                removed += 1
            except OSError:
                continue  # đang dùng: để lần sau
    return removed


def cleanup(now: float | None = None, log_dir: Path | None = None, data_dir: Path | None = None) -> dict:
    """Một lần dọn; trả về việc đã làm (để ghi log và cho test)."""
    now = time.time() if now is None else now
    log_dir = LOG_DIR if log_dir is None else log_dir
    done = {"query_log_rotated": rotate_if_large(log_dir / "query.log"), "attachments": 0,
            "staging": remove_stale_staging(now, data_dir), "file_changes": 0, "file_copies": 0}
    try:
        from app.core import file_changes, file_copies

        done["file_changes"], done["file_copies"] = file_changes.cleanup(now), file_copies.cleanup(now)
    except Exception:
        logger.warning("retention: could not clean the kept file copies", exc_info=True)
    try:
        from app.core import user_files  # lười như dưới

        user_files.purge()
        from app import chat_store  # lười: run_local nhập module này lúc khởi động desktop

        done["attachments"] = chat_store.purge_attachments(now)
    except Exception:
        logger.warning("retention: could not purge expired attachments", exc_info=True)
    if done["query_log_rotated"] or done["attachments"] or done["staging"] or done["file_changes"] or done["file_copies"]:
        logger.info("retention: %s", done)
    return done


def run_due(now: float | None = None) -> dict | None:
    """Việc nền: dọn ở lần gọi đầu (lúc app khởi động) rồi mỗi ``EVERY_SECONDS``; gọi giữa chừng thì không làm gì."""
    global _last_run
    now = time.time() if now is None else now
    with _lock:
        if _last_run is not None and now - _last_run < EVERY_SECONDS:
            return None
        _last_run = now
    return cleanup(now)

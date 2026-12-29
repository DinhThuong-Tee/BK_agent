"""Dọn data/ và logs/ (app/core/retention.py) trên thư mục tạm: xoay vòng query.log, xóa chữ tệp đính kèm hết hạn,
xóa thư mục cài dở cũ, không đụng hồ sơ học tập, lịch, khóa, cài đặt; lịch chạy lúc khởi động và mỗi giờ."""
import os
import threading

import pytest
from fastapi.testclient import TestClient

from app import chat_postgres, chat_store
from app.core import retention
from app.main import app
from app.core import background_jobs

RUN_DUE = retention.run_due  # conftest thay run_due bằng hàm rỗng; giữ bản thật để test lịch chạy
NOW = 1_500_000_000.0
DAY = 86400

# Những thứ retention không bao giờ được xóa, dù cũ hay lớn (docs/data_retention.md).
PROTECTED = (
    "private_graph.sqlite3", "telegram-calendar.sqlite3", "planner.sqlite3", "tkb/hk20261.xlsx",
    "model-keys.bin", "model-settings.json", "personalization.json", "google-calendar-token.bin",
    "student-mail-gmail-token.bin", "telegram-token.bin", "memories/USER.md", "memories/MEMORY.md", "SOUL.md",
    "ollama/models/blobs/sha256-x", "ollama/ollama.exe", "python-wasi/3.15.2/python.wasm",
    "webview/EBWebView/Default/Cookies", "hust-browser/Default/Cookies", "hust-browser-msedge/Default/Cookies",
)


@pytest.fixture
def root(tmp_path):
    data, logs = tmp_path / "data", tmp_path / "logs"
    for name in PROTECTED:
        path = data / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(b"x" * 64)
        os.utime(path, (NOW - 400 * DAY, NOW - 400 * DAY))
    logs.mkdir()
    return data, logs


def staging(data, folder, name, age_days):
    path = data / folder / name
    (path / "sub").mkdir(parents=True)
    (path / "sub" / "part.bin").write_bytes(b"x")
    os.utime(path, (NOW - age_days * DAY, NOW - age_days * DAY))
    return path


def test_query_log_rotates_once_it_passes_the_limit(root, monkeypatch):
    data, logs = root
    monkeypatch.setattr(retention, "LOG_BYTES", 100)
    monkeypatch.setattr(retention.rotate_if_large, "__defaults__", (100, 3))
    (logs / "query.log").write_bytes(b"q" * 200)
    (logs / "app.log").write_bytes(b"a" * 200)  # RotatingFileHandler giữ trần của nó; không làm gì ở đây
    done = retention.cleanup(now=NOW, log_dir=logs, data_dir=data)
    assert done["query_log_rotated"] is True
    assert not (logs / "query.log").exists() and (logs / "query.log.1").read_bytes() == b"q" * 200
    assert (logs / "app.log").read_bytes() == b"a" * 200
    (logs / "query.log").write_bytes(b"q")
    assert retention.cleanup(now=NOW, log_dir=logs, data_dir=data)["query_log_rotated"] is False


def test_expired_attachment_text_goes_without_waiting_for_the_next_upload(root, monkeypatch):
    data, logs = root
    chat_store.put_attachment("s1", "old", "chữ OCR cũ")
    chat_store.put_attachment("s1", "fresh", "chữ OCR mới")
    chat_store.record_exchange("s1", "r1", "câu hỏi", {"answer": "trả lời"})
    with chat_store.connection() as conn:
        conn.execute("UPDATE attachments SET expires=? WHERE id='old'", (NOW - 1,))
        conn.execute("UPDATE attachments SET expires=? WHERE id='fresh'", (NOW + 3600,))
    assert retention.cleanup(now=NOW, log_dir=logs, data_dir=data)["attachments"] == 1
    with chat_store.connection() as conn:
        assert [row[0] for row in conn.execute("SELECT id FROM attachments")] == ["fresh"]
    assert len(chat_store.transcript("s1")) == 2  # lịch sử chat không bị đụng


def test_purge_goes_to_postgres_when_it_is_the_chat_store(monkeypatch):
    seen = []
    monkeypatch.setattr(chat_store, "postgres_url", lambda: "postgresql://x")
    monkeypatch.setattr(chat_postgres, "purge_attachments", lambda dsn, now: seen.append((dsn, now)) or 3)
    assert chat_store.purge_attachments(NOW) == 3 and seen == [("postgresql://x", NOW)]


def test_a_failed_purge_does_not_stop_the_rest(root, monkeypatch):
    data, logs = root
    def boom(now=None):
        raise OSError("kho chat bị khóa")
    monkeypatch.setattr(chat_store, "purge_attachments", boom)
    old = staging(data, "ollama", ".install-abc", 3)
    done = retention.cleanup(now=NOW, log_dir=logs, data_dir=data)
    assert done == {"query_log_rotated": False, "attachments": 0, "staging": 1, "file_changes": 0, "file_copies": 0} and not old.exists()


def test_only_old_interrupted_install_folders_are_removed(root):
    data, logs = root
    old_ollama = staging(data, "ollama", ".install-old", 2)
    new_ollama = staging(data, "ollama", ".install-new", 0.1)  # một lần cài đang chạy
    old_wasi = staging(data, "python-wasi", "python-wasi-old", 5)
    other = staging(data, "ollama", "models-old", 30)  # không khớp mẫu tên
    assert retention.cleanup(now=NOW, log_dir=logs, data_dir=data)["staging"] == 2
    assert not old_ollama.exists() and not old_wasi.exists() and new_ollama.exists() and other.exists()


def test_records_calendar_keys_and_settings_are_never_touched(root, monkeypatch):
    data, logs = root
    monkeypatch.setattr(retention.rotate_if_large, "__defaults__", (1, 3))
    retention.cleanup(now=NOW + 3650 * DAY, log_dir=logs, data_dir=data)  # mười năm sau, trần 1 byte
    for name in PROTECTED:
        assert (data / name).read_bytes() == b"x" * 64, name


def test_default_folders_are_read_at_call_time(root, monkeypatch):
    data, logs = root
    monkeypatch.setattr(retention, "DATA_DIR", data)
    monkeypatch.setattr(retention, "LOG_DIR", logs)
    old = staging(data, "python-wasi", "python-wasi-x", 3)
    assert retention.cleanup(now=NOW)["staging"] == 1 and not old.exists()


def test_runs_at_once_then_hourly(monkeypatch):
    calls = []
    monkeypatch.setattr(retention, "_last_run", None)
    monkeypatch.setattr(retention, "cleanup", lambda now=None: calls.append(now) or {})
    for t in (NOW, NOW + 60, NOW + 3599, NOW + 3600, NOW + 3700):
        RUN_DUE(now=t)
    assert calls == [NOW, NOW + 3600]


def test_app_start_cleans_once_and_hands_the_hourly_run_to_the_worker(monkeypatch):
    started = []
    monkeypatch.setattr(retention, "run_due", lambda now=None: started.append("run"))
    monkeypatch.setattr(background_jobs, "jobs", [])
    monkeypatch.setattr(background_jobs, "start", lambda: None)
    monkeypatch.setattr(background_jobs, "stop", lambda: None)
    with TestClient(app):
        pass
    for thread in threading.enumerate():
        if thread.name == "retention-cleanup":
            thread.join(timeout=5)
    assert started == ["run"] and retention.run_due in background_jobs.jobs

"""Dọn ảnh dẫn đường (app/skill_runtime/wayfinding/image_cleanup.py), trên thư mục tạm: ảnh lâu không mở quá N ngày,
thư mục vượt M MB, ảnh mà tin nhắn 24 giờ qua còn trỏ tới, ảnh nền, lịch chạy lúc khởi động và mỗi giờ."""
import json
import os
import threading
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app import chat_store
from app.main import app
from app.skill_runtime.personal_calendar import telegram_calendar
from mcp_servers.services.wayfinding import directions, render
from app.skill_runtime.wayfinding import image_cleanup

RUN_DUE = image_cleanup.run_due  # conftest thay run_due bằng hàm rỗng; giữ bản thật để test lịch chạy
NOW = 1_500_000_000.0  # 2017: mọi giờ trong test đều trước giờ thật
DAY = 86400
MB = 1024 * 1024


@pytest.fixture(autouse=True)
def folder(tmp_path, monkeypatch):
    out = tmp_path / "out"
    out.mkdir()
    monkeypatch.setattr(render, "OUT", out)
    monkeypatch.setattr(render, "basemap_id", lambda: "b" * 20)
    return out


def image(folder, n, age_days, size=1024):
    path = folder / f"{n:020x}.png"
    path.write_bytes(b"\x89PNG" + b"\0" * (size - 4))
    os.utime(path, (NOW - age_days * DAY, NOW - age_days * DAY))
    return path


def answer_with(*images, at=NOW):
    """Một câu trả lời đã lưu (receipt) có thẻ route_map trỏ tới các ảnh, được yêu cầu lúc ``at``."""
    request = str(uuid4())
    chat_store.claim_receipt("s1", request, "fp")
    actions = [{"type": "route_map", "image_url": f"/v1/wayfinding/image/{i}"} for i in images]
    chat_store.put_receipt("s1", request, "fp", {"answer": "Đường đi", "actions": actions})
    with chat_store.connection() as conn:
        conn.execute("UPDATE receipts SET created_at=? WHERE request=?", (at, request))


def names(folder):
    return sorted(p.stem for p in folder.glob("*.png"))


def test_images_not_opened_for_n_days_are_removed(folder):
    old, recent = image(folder, 1, 31), image(folder, 2, 29)
    (folder / "notes.txt").write_text("không phải ảnh", encoding="utf-8")
    (folder / "ABC.png").write_bytes(b"x")  # tên không phải id ảnh: không đụng tới
    assert image_cleanup.cleanup(now=NOW, max_days=30, max_mb=100) == 1
    assert not old.exists() and recent.exists()
    assert (folder / "notes.txt").exists() and (folder / "ABC.png").exists()


def test_over_m_mb_the_least_recently_opened_go_first(folder):
    for n in range(5):
        image(folder, n, 10 - n, size=MB)  # ảnh 0 lâu không mở nhất
    assert image_cleanup.cleanup(now=NOW, max_days=30, max_mb=3) == 2
    assert names(folder) == [f"{n:020x}" for n in (2, 3, 4)]


def test_an_image_a_message_of_the_last_24_hours_uses_is_kept(folder):
    kept, gone = image(folder, 1, 90, size=MB), image(folder, 2, 90, size=MB)
    stale = image(folder, 3, 90, size=MB)
    answer_with(kept.stem, at=NOW - 23 * 3600)
    answer_with(stale.stem, at=NOW - 25 * 3600)  # tin nhắn quá 24 giờ: không còn giữ ảnh
    assert image_cleanup.cleanup(now=NOW, max_days=30, max_mb=1) == 2
    assert names(folder) == [kept.stem] and not gone.exists() and not stale.exists()


def test_the_basemap_and_a_just_drawn_image_are_never_removed(folder):
    base = folder / ("b" * 20 + ".png")
    base.write_bytes(b"\x89PNG" + b"\0" * MB)
    os.utime(base, (NOW - 400 * DAY, NOW - 400 * DAY))
    fresh = image(folder, 1, 0, size=MB)  # vẽ trong lượt đang chạy, receipt chưa lưu
    assert image_cleanup.cleanup(now=NOW, max_days=1, max_mb=1) == 0
    assert base.exists() and fresh.exists()


def test_nothing_is_removed_when_the_chat_store_cannot_be_read(folder, monkeypatch):
    def broken(since):
        raise RuntimeError("database is locked")
    monkeypatch.setattr(chat_store, "responses_since", broken)
    old = image(folder, 1, 400)
    assert image_cleanup.cleanup(now=NOW, max_days=30, max_mb=100) == 0
    assert old.exists()


def test_a_stale_temporary_file_is_removed(folder):
    tmp = folder / "abc.123.tmp"
    tmp.write_bytes(b"x")
    os.utime(tmp, (NOW - 2 * 3600, NOW - 2 * 3600))
    image_cleanup.cleanup(now=NOW, max_days=30, max_mb=100)
    assert not tmp.exists()


def test_n_and_m_come_from_the_settings(folder, monkeypatch):
    import dataclasses
    monkeypatch.setattr(image_cleanup, "settings", dataclasses.replace(
        image_cleanup.settings, wayfinding_image_max_days=5, wayfinding_image_max_mb=1000))
    gone, kept = image(folder, 1, 6), image(folder, 2, 4)
    assert image_cleanup.cleanup(now=NOW) == 1 and kept.exists() and not gone.exists()


def test_runs_at_once_then_hourly(folder, monkeypatch):
    calls = []
    monkeypatch.setattr(image_cleanup, "_last_run", None)
    monkeypatch.setattr(image_cleanup, "cleanup", lambda now=None: calls.append(now) or 0)
    for t in (NOW, NOW + 60, NOW + 3599, NOW + 3600, NOW + 3700):
        RUN_DUE(now=t)
    assert calls == [NOW, NOW + 3600]


def test_the_reminder_worker_runs_background_jobs_and_survives_their_errors(monkeypatch):
    calls = []
    def boom():
        raise RuntimeError("hỏng")
    monkeypatch.setattr(telegram_calendar, "background_jobs", [])
    telegram_calendar.add_background_job(boom)
    telegram_calendar.add_background_job(lambda: calls.append(1))
    telegram_calendar.add_background_job(boom)  # thêm lại cùng việc: không chạy hai lần
    telegram_calendar.run_background_jobs()
    assert calls == [1] and len(telegram_calendar.background_jobs) == 2


def test_app_start_cleans_once_and_hands_the_hourly_run_to_the_worker(monkeypatch):
    started = []
    monkeypatch.setattr(image_cleanup, "run_due", lambda now=None: started.append("run") or 0)
    monkeypatch.setattr(telegram_calendar, "background_jobs", [])
    monkeypatch.setattr(telegram_calendar, "start_worker", lambda: None)
    monkeypatch.setattr(telegram_calendar, "stop_worker", lambda: None)
    with TestClient(app):
        pass
    for thread in threading.enumerate():
        if thread.name == "wayfinding-cleanup":
            thread.join(timeout=5)
    assert started == ["run"]
    assert telegram_calendar.background_jobs[0] == image_cleanup.run_due  # sau đó là retention.run_due


def test_opening_an_image_marks_it_used_so_it_is_kept(folder):
    old = image(folder, 1, 40)
    with TestClient(app) as client:
        assert client.get(f"/v1/wayfinding/image/{old.stem}").status_code == 200
    assert old.stat().st_mtime > NOW  # giờ mở = bây giờ
    assert image_cleanup.cleanup(now=old.stat().st_mtime + DAY, max_days=30, max_mb=100) == 0 and old.exists()


def test_a_route_drawn_again_is_marked_used(folder):
    """Skills review 2026-12-08: ảnh được trả lại từ bộ nhớ đệm giữ giờ tạo, nên bị xóa khi vẫn đang dùng."""
    def route_image():
        return directions.answer("TC-208 từ thư viện")[2][0]["image_url"].rsplit("/", 1)[1]

    first = route_image()
    path = folder / f"{first}.png"
    os.utime(path, (1_000_000, 1_000_000))
    assert route_image() == first
    assert path.stat().st_mtime > 1_000_000

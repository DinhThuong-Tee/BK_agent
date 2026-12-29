"""The window when the app does not start (desktop/trouble.py)."""
from __future__ import annotations

import pytest

from app.core import diagnostics
from desktop.trouble import AfterFailure, page


@pytest.fixture
def act(tmp_path):
    done = []
    actions = AfterFailure(again=lambda: done.append("again"), back=lambda: done.append("back") or True, close=lambda: done.append("close"),
                           ask_save_path=lambda name: str(tmp_path / name))
    actions.done = done
    return actions


def test_going_back_is_offered_only_when_there_is_a_version_before():
    assert "id='back'" not in page(None) and "Quay lại bản 0.1.0" in page("0.1.0")
    assert "<script>x" not in page("<script>x")
    for button in ("again", "report"):
        assert f"id='{button}'" in page(None)


def test_each_button_does_its_one_thing(act):
    assert "mở lại" in act("again") and act.done == ["again"]
    assert "quay lại" in act("back") and act.done == ["again", "back", "close"]
    assert act("something else") == act(None) == "" and len(act.done) == 3


def test_an_installer_windows_refuses_leaves_the_window_open(act):
    act.back = lambda: False
    assert "Chưa chạy được" in act("back") and act.done == []


def test_the_diagnostic_file_is_saved_where_the_student_says(act, tmp_path, monkeypatch):
    monkeypatch.setattr(diagnostics, "report", lambda: "gói\nchẩn đoán\n")
    assert act("report").startswith("Đã lưu: ")
    assert next(tmp_path.glob("*.txt")).read_bytes() == "\ufeffgói\r\nchẩn đoán\r\n".encode("utf-8")
    act.ask_save_path = lambda name: None
    assert act("report") == ""  # the dialog was closed

    def broken():
        raise OSError("disk")
    monkeypatch.setattr(diagnostics, "report", broken)
    act.ask_save_path = lambda name: str(tmp_path / "x.txt")
    assert "app.log" in act("report")

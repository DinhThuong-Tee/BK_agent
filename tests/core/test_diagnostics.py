"""The diagnostic file (app/core/diagnostics.py): enough to help with, nothing that is the student's own."""
from __future__ import annotations

import pytest

from app.core import diagnostics, paths


@pytest.fixture
def home(tmp_path, monkeypatch):
    monkeypatch.setattr(paths, "HOME", tmp_path)
    (tmp_path / "logs").mkdir()
    return tmp_path


def test_it_holds_the_versions_the_check_and_the_end_of_the_logs(home):
    (home / "logs" / "app.log").write_text("\n".join(f"line {n}" for n in range(1000)), encoding="utf-8")
    text = diagnostics.report([("Ổ đĩa", "ok", "Còn 90 GB")])
    assert "[ok] Ổ đĩa: Còn 90 GB" in text and "Phiên bản:" in text
    assert "line 999" in text and "line 600\n" in text and "line 599\n" not in text
    assert "=== setup.log, 80 dòng cuối ===\n(không có)" in text


def test_the_log_of_the_installer_is_read_in_its_own_encoding(home):
    (home / "logs" / "setup.log").write_bytes("2026-12-29   Đã đổi bản".encode("utf-16-le"))
    assert "Đã đổi bản" in diagnostics.report()


def test_only_the_end_of_a_huge_log_is_read(home):
    (home / "logs" / "setup.log").write_bytes(b"start of it\n" + b"x\n" * diagnostics.MAX_TAIL + b"the end\n")
    text = diagnostics.report()
    assert "the end" in text and "start of it" not in text


def test_keys_names_mail_and_the_windows_account_are_left_out(home, monkeypatch, tmp_path):
    account = tmp_path / "Users" / "lan.tran68"
    monkeypatch.setattr(diagnostics.Path, "home", lambda: account)
    monkeypatch.setattr(diagnostics.personalization, "load", lambda: {"name": "Lan Trần"})
    (home / "logs" / "app.log").write_text(
        f"open {account}\\AppData\\x.db\napi_key=sk-abcdefghijklmnopqrstuvwxyz123456\nmail lan@sis.hust.edu.vn số 0912345678\n"
        "xin chào Lan Trần\nowner LAN.TRAN68\nmssv 20221234", encoding="utf-8")
    text = diagnostics.report()
    for own in ("lan.tran68", "LAN.TRAN68", "sk-abcdef", "lan@sis", "0912345678", "Lan Trần", "20221234"):
        assert own not in text, own
    assert "<thư mục của bạn>" in text


def test_it_is_written_also_when_the_settings_cannot_be_read(home, monkeypatch):
    def broken():
        raise ValueError("bad file")
    monkeypatch.setattr(diagnostics.personalization, "load", broken)
    assert "BK-Agent, gói chẩn đoán" in diagnostics.report()

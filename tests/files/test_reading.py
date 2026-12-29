"""Listing, searching and reading, each within its limit (services/work_folder/reading.py)."""
from __future__ import annotations

import pytest

from mcp_servers.services.work_folder import inside, reading


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "mon-hoc"
    place.mkdir()
    return place


def test_encodings(root):
    text = "Điểm giữa kỳ: 8,5\r\nHết"
    (root / "a.txt").write_bytes(text.encode("utf-8"))
    (root / "b.txt").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    (root / "c.txt").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    for name in ("a.txt", "b.txt", "c.txt"):
        assert reading.read_file(root, name) == {"path": name, "lines": "1-2/2", "text": "Điểm giữa kỳ: 8,5\nHết"}
    (root / "cu.txt").write_bytes(b"\xd0i\xea\xecm")
    old = reading.read_file(root, "cu.txt")
    assert old["text"].startswith("Đi") and "không sửa tệp này" in old["note"]
    (root / "x.bin").write_bytes(b"MZ\x00\x01")
    with pytest.raises(inside.Refused, match="không phải tệp chữ"):
        reading.read_file(root, "x.bin")


def test_a_long_file_comes_in_pages(root):
    (root / "dai.txt").write_text("\n".join(f"dòng {n}" for n in range(1, 701)), encoding="utf-8")
    first = reading.read_file(root, "dai.txt")
    assert first["lines"] == "1-300/700" and "start_line=301" in first["note"]
    last = reading.read_file(root, "dai.txt", 601)
    assert last["lines"] == "601-700/700" and "note" not in last
    with pytest.raises(inside.Refused, match="700 dòng"):
        reading.read_file(root, "dai.txt", 701)
    (root / "rong.txt").write_text("x" * 20_000 + "\ncuối", encoding="utf-8")
    wide = reading.read_file(root, "rong.txt")
    assert len(wide["text"]) == reading.PAGE_CHARS and "ký tự đầu" in wide["note"] and "start_line=2" in wide["note"]


def test_limits(root, monkeypatch):
    monkeypatch.setattr(reading, "TEXT_BYTES", 100)
    (root / "to.txt").write_text("a" * 101, encoding="utf-8")
    with pytest.raises(inside.Refused, match="quá lớn"):
        reading.read_file(root, "to.txt")
    for number in range(reading.LISTED + 5):
        (root / f"t{number:03}.txt").write_text("mẫu\n" * 3, encoding="utf-8")
    listed = reading.list_files(root)
    assert len(listed["entries"]) == reading.LISTED and "Chỉ hiện" in listed["note"]
    found = reading.search_files(root, "MẪU")
    assert len(found["lines"]) == reading.FOUND and "Đã dừng" in found["note"]
    monkeypatch.setattr(reading, "SEARCH_SECONDS", -1.0)
    assert "Đã dừng" in reading.search_files(root, "mẫu")["note"]


def test_search_reads_names_and_lines_but_no_regular_expression(root):
    (root / "con").parent.joinpath("node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("giải tích", encoding="utf-8")
    (root / "Giải tích 1.md").write_text("a.c\nabc\nBài GIẢI TÍCH số 1", encoding="utf-8")
    found = reading.search_files(root, "giải tích")
    assert found["names"] == ["Giải tích 1.md"] and found["lines"] == [{"path": "Giải tích 1.md", "line": 3, "text": "Bài GIẢI TÍCH số 1"}]
    assert [row["line"] for row in reading.search_files(root, "a.c")["lines"]] == [1]
    with pytest.raises(inside.Refused):
        reading.search_files(root, "x", "khong-co")


def test_a_folder_is_no_file_and_a_file_no_folder(root):
    (root / "a").mkdir()
    (root / "b.txt").write_text("", encoding="utf-8")
    for call in (lambda: reading.read_file(root, "a"), lambda: reading.list_files(root, "b.txt"), lambda: reading.read_file(root, "khong-co.txt")):
        with pytest.raises(inside.Refused):
            call()
    assert reading.read_file(root, "b.txt")["text"] == ""


def test_onedrive_files_that_are_not_here_are_not_downloaded_by_a_search(root, monkeypatch):
    (root / "a.txt").write_text("mẫu", encoding="utf-8")
    monkeypatch.setattr(reading, "_NOT_HERE", 0x20 | 0x80)  # ARCHIVE | NORMAL: the file now counts as one
    found = reading.search_files(root, "mẫu")
    assert found["lines"] == [] and "OneDrive" in found["note"]

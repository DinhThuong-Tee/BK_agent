"""Listing, searching and reading, each within its limit (services/computer_files/reading.py)."""
from __future__ import annotations

import os
import time

import pytest

from mcp_servers.services.computer_files import inside, places, reading


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "mon-hoc"
    place.mkdir()
    return place


def at(root, path=""):
    return f"{places.real(root)}/{path}".replace("\\", "/").rstrip("/")


def read(root, path, *rest):
    return reading.read_file(at(root, path), *rest)


def search(root, text, documents=None):
    return reading.search_files(text, at(root), documents)


def names(found):
    return [file["path"].rsplit("/", 1)[-1] for file in found["files"]]


def test_encodings(root):
    text = "Điểm giữa kỳ: 8,5\r\nHết"
    (root / "a.txt").write_bytes(text.encode("utf-8"))
    (root / "b.txt").write_bytes(b"\xef\xbb\xbf" + text.encode("utf-8"))
    (root / "c.txt").write_bytes(b"\xff\xfe" + text.encode("utf-16-le"))
    for name in ("a.txt", "b.txt", "c.txt"):
        assert read(root, name) == {"path": at(root, name), "lines": "1-2/2", "text": "Điểm giữa kỳ: 8,5\nHết"}
    (root / "cu.txt").write_bytes(b"\xd0i\xea\xecm")
    old = read(root, "cu.txt")
    assert old["text"].startswith("Đi") and "không sửa tệp này" in old["note"]
    (root / "x.bin").write_bytes(b"MZ\x00\x01")
    with pytest.raises(inside.Refused, match="không phải tệp chữ"):
        read(root, "x.bin")


def test_a_long_file_comes_in_pages(root):
    (root / "dai.txt").write_text("\n".join(f"dòng {n}" for n in range(1, 701)), encoding="utf-8")
    first = read(root, "dai.txt")
    assert first["lines"] == "1-300/700" and "start_line=301" in first["note"]
    last = read(root, "dai.txt", 601)
    assert last["lines"] == "601-700/700" and "note" not in last
    with pytest.raises(inside.Refused, match="700 dòng"):
        read(root, "dai.txt", 701)
    (root / "rong.txt").write_text("x" * 20_000 + "\ncuối", encoding="utf-8")
    wide = read(root, "rong.txt")
    assert len(wide["text"]) == reading.PAGE_CHARS and "ký tự đầu" in wide["note"] and "start_line=2" in wide["note"]


def test_limits(root, monkeypatch):
    monkeypatch.setattr(reading, "TEXT_BYTES", 100)
    (root / "to.txt").write_text("a" * 101, encoding="utf-8")
    with pytest.raises(inside.Refused, match="quá lớn"):
        read(root, "to.txt")
    for number in range(reading.LISTED + 5):
        (root / f"t{number:03}.txt").write_text("mẫu\n" * 5, encoding="utf-8")
    listed = reading.list_files(at(root))
    assert len(listed["entries"]) == reading.LISTED and "Chỉ hiện" in listed["note"]
    found = search(root, "MẪU")
    assert len(found["files"]) == reading.FOUND and "Chưa xem hết" in found["note"] and all(len(file["lines"]) == reading.MATCHES for file in found["files"])
    monkeypatch.setattr(reading, "SEARCH_SECONDS", -1.0)
    assert "Chưa xem hết" in search(root, "mẫu")["note"]


def test_without_a_folder_the_students_own_ones_and_the_drives(root, monkeypatch):
    monkeypatch.setattr(places, "starts", lambda: [root, root.parent])
    assert [entry["path"] for entry in reading.list_files()["entries"]] == [at(root) + "/", at(root.parent) + "/"]


def test_a_search_reads_names_and_lines_but_no_regular_expression(root):
    (root / "node_modules").mkdir()
    (root / "node_modules" / "x.js").write_text("giải tích", encoding="utf-8")
    (root / "Giải tích 1").mkdir()
    (root / "ghi chu.md").write_text("a.c\nabc\nBài GIẢI TÍCH số 1", encoding="utf-8")
    for name in ("GiaiTich_de-thi.zip", "giai-tich.txt", "Đề thi giải tích 2.txt", "thi giải.txt"):
        (root / name).write_text("", encoding="utf-8")
    found = search(root, "giải tích")
    assert found["folders"] == [at(root, "Giải tích 1") + "/"]
    assert sorted(names(found)) == sorted(["GiaiTich_de-thi.zip", "giai-tich.txt", "Đề thi giải tích 2.txt", "ghi chu.md"])
    assert found["files"][-1]["lines"] == [{"line": 3, "text": "Bài GIẢI TÍCH số 1"}]  # a name comes before what is in a file
    assert [line["line"] for line in search(root, "a.c")["files"][0]["lines"]] == [1]
    with pytest.raises(inside.Refused):
        reading.search_files("x", at(root, "khong-co"))


def test_the_likeliest_file_comes_first(root, tmp_path, monkeypatch):
    """A name before what is in a file, a document before code, the student's own folders before the drive, then the newest."""
    drive = tmp_path / "o-dia"
    drive.mkdir()
    monkeypatch.setattr(places, "starts", lambda: [root, tmp_path])  # one lies in the other: each folder is looked at once
    old = time.time() - 86400
    for place, name, when in ((root, "a.py", 0), (root, "b.txt", old), (root, "c.txt", 0), (drive, "d.pdf", 0), (root, "e.docx", old), (drive, "ma trận.py", 0)):
        (place / name).write_text("ma trận", encoding="utf-8")
        if when:
            os.utime(place / name, (when, when))
    found = reading.search_files("ma trận", "", lambda path, info: "bài về\nma\ntrận" if path.endswith(".docx") else "ma trận")
    assert names(found) == ["ma trận.py", "e.docx", "d.pdf", "c.txt", "b.txt", "a.py"]
    assert found["files"][1]["lines"] == [{"line": 2, "text": "ma"}]  # also where a line of a PDF breaks in it


def test_documents_are_searched_by_the_app_only(root):
    (root / "a.docx").write_bytes(b"PK")
    assert search(root, "xác suất")["files"] == []
    assert names(search(root, "xác suất", lambda path, info: "Xác suất thống kê")) == ["a.docx"]
    with pytest.raises(inside.Refused, match="chỉ app BK-Agent"):
        read(root, "a.docx")


def test_a_folder_is_no_file_and_a_file_no_folder(root):
    (root / "a").mkdir()
    (root / "b.txt").write_text("", encoding="utf-8")
    for call in (lambda: read(root, "a"), lambda: reading.list_files(at(root, "b.txt")), lambda: read(root, "khong-co.txt")):
        with pytest.raises(inside.Refused):
            call()
    assert read(root, "b.txt")["text"] == ""


def test_onedrive_files_that_are_not_here_are_not_downloaded_by_a_search(root, monkeypatch):
    (root / "a.txt").write_text("mẫu", encoding="utf-8")
    (root / "mẫu.txt").write_text("x", encoding="utf-8")
    monkeypatch.setattr(reading, "_NOT_HERE", 0x20 | 0x80)  # ARCHIVE | NORMAL: the file now counts as one
    found = search(root, "mẫu")
    assert names(found) == ["mẫu.txt"] and "OneDrive" in found["note"]

"""Edited copies (app/core/file_copies.py): the file of the computer never changes, whatever is made, shown, saved or dropped."""
from __future__ import annotations

import os
import time

import pytest

from app.core import file_copies
from app.core.documents import office
from app.core.file_copies import CopyError
from mcp_servers.services.computer_files import places
from tests.files import made
from tests.files.test_file_changes import hashes


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "Bài tập"
    place.mkdir()
    (place / "a.docx").write_bytes(made.word("Hạn nộp: thứ hai", "Kết"))
    (place / "b.pdf").write_bytes(made.pdf(["The teacher is strict"]))
    (place / "c.txt").write_text("một\nhai\n", encoding="utf-8", newline="\n")
    places.switch(True)
    return place


@pytest.fixture(autouse=True)
def _no_office(monkeypatch):
    """Office is not called from the tests: it takes seconds and may be in use."""
    monkeypatch.setattr(office, "_installed", lambda program: False)


def at(root, name):
    return f"{places.real(root)}/{name}".replace("\\", "/")


def edited(root, name="a.docx", old="thứ hai", new="thứ sáu"):
    return file_copies.make("Đổi hạn", at(root, name), [{"old": old, "new": new}])


def test_the_copy_is_made_shown_and_edited_on_while_the_file_stays(root):
    before = hashes(root)
    first = edited(root)
    assert (first["name"], first["source"], first["kind"], first["added"], first["removed"]) == ("a (bản sửa).docx", at(root, "a.docx"), "word", 1, 1)
    assert [(line["kind"], line["text"]) for line in first["lines"]] == [("del", "Hạn nộp: thứ hai"), ("add", "Hạn nộp: thứ sáu"), ("same", "Kết")]
    second = file_copies.make("Đổi kết", file_copies.path_of(first), [{"old": "Kết", "new": "Hết"}])
    assert second["id"] != first["id"] and second["name"] == first["name"] and second["added"] == 2  # still compared with the file it began with
    assert "thứ sáu" in file_copies.view(second["id"], "new")["text"] and "thứ hai" in file_copies.view(second["id"], "old")["text"]
    assert "Kết" in file_copies.view(first["id"], "new")["text"]
    assert [found["id"] for found in file_copies.recent()] == [second["id"], first["id"]]
    file_copies.discard(second["id"])
    with pytest.raises(KeyError):
        file_copies.view(second["id"], "new")
    assert hashes(root) == before


def test_a_pdf_is_shown_by_its_pages_and_word_by_its_text_without_office(root):
    found = edited(root, "b.pdf", "strict", "kind")
    assert file_copies.view(found["id"], "new") == {"pages": 1, "text": "", "note": ""} == file_copies.view(found["id"], "old")
    assert file_copies.page(found["id"], "new", 0, 300) != file_copies.page(found["id"], "old", 0, 300)
    with pytest.raises(IndexError):
        file_copies.page(found["id"], "new", 1, 300)
    word = file_copies.view(edited(root)["id"], "new")
    assert word["pages"] == 0 and "thứ sáu" in word["text"] and "tải về vẫn đủ định dạng" in word["note"]


def test_office_makes_the_pages_once(root, monkeypatch):
    calls = []
    monkeypatch.setattr(office, "as_pdf", lambda data, suffix: calls.append(suffix) or made.pdf(["x"], ["y"]))
    found = edited(root)
    assert file_copies.view(found["id"], "new")["pages"] == 2
    file_copies.page(found["id"], "new", 1, 300)
    assert calls == [".docx"]


def test_an_old_word_file_becomes_a_new_one(root, monkeypatch):
    (root / "cu.doc").write_bytes(b"\xd0\xcf\x11\xe0")
    with pytest.raises(CopyError, match="Microsoft Word"):
        edited(root, "cu.doc")
    monkeypatch.setattr(office, "modern", lambda data, suffix: made.word("Hạn nộp: thứ hai"))
    assert edited(root, "cu.doc")["name"] == "cu (bản sửa).docx"


def test_a_new_file_and_a_text_file(root):
    found = file_copies.make("Viết tóm tắt", "D:/x/Tóm tắt.docx", content="# Tóm tắt\n\nmột")
    assert (found["name"], found["source"], found["removed"]) == ("Tóm tắt.docx", "", 0) and found["added"] == 2
    with pytest.raises(KeyError):
        file_copies.view(found["id"], "old")
    text = edited(root, "c.txt", "hai", "HAI")
    assert file_copies.view(text["id"], "new") == {"pages": 0, "text": "một\nHAI\n", "note": ""}


@pytest.mark.parametrize("path, edits, content, why", [
    ("c.txt", [("ba", "x")], None, "không có trong tệp"), ("c.txt", [("hai", "hai")], None, "không đổi chữ nào"), ("c.txt", [("hai", "[tên đã che]")], None, "đã che"),
    ("c.txt", [("hai", "-----BEGIN PRIVATE KEY-----")], None, "khóa"), ("c.txt", [("hai", "x" * 12_001)], None, "tối đa"), (".env", [("a", "b")], None, "khóa"),
    ("khong-co.txt", [("a", "b")], None, "Không có «"), ("../c.txt", [("a", "b")], None, "đầy đủ"), ("c.txt", [("a", "b")], "x", "chỉ dùng content"),
    ("x.pdf", None, "x", "tạo mới được"), ("...", None, "x", "Cần tên"), ("[tên đã che].md", None, "x", "đã che"), ("c.txt", None, None, "bằng edits")])
def test_copies_that_are_refused(root, path, edits, content, why):
    with pytest.raises(CopyError, match=why):
        file_copies.make("x", at(root, path) if content is None or edits else path, [{"old": old, "new": new} for old, new in edits] if edits else None, content=content)
    assert file_copies.recent() == []


def test_nothing_is_made_while_the_switch_is_off(root):
    places.switch(False)
    with pytest.raises(CopyError, match="chưa được phép"):
        edited(root)


def test_saving_never_goes_over_the_file_it_came_from(root, tmp_path):
    before, found = hashes(root), edited(root)
    os.link(root / "a.docx", tmp_path / "cung-mot-tep.docx")
    for target in (root / "a.docx", str(root / "A.DOCX"), root / ".." / "Bài tập" / "a.docx", tmp_path / "cung-mot-tep.docx"):
        with pytest.raises(CopyError, match="tệp gốc"):
            file_copies.save(found["id"], target)
    with pytest.raises(CopyError, match="đuôi .docx"):
        file_copies.save(found["id"], root / "a.exe")
    assert hashes(root) == before
    file_copies.save(found["id"], root / "a (bản sửa).docx")
    assert (root / "a (bản sửa).docx").read_bytes() == file_copies.data(found["id"]) and (root / "a.docx").read_bytes() == file_copies.data(found["id"], "old")


def test_ids_that_are_none(root):
    for bad in ("../../x", "", "A" * 12, "b" * 12, "bcd/../bcdfg"):
        for call in (file_copies.info, file_copies.data, file_copies.discard):
            with pytest.raises(KeyError):
                call(bad)
    for path in ("ban-sua/", "ban-sua/x", "ban-sua/../../a.txt", "ban-sua/bcdfghjkmnpq/a.docx"):
        with pytest.raises(CopyError, match="không còn giữ"):
            file_copies.read(path)


def test_old_copies_go(root):
    found = edited(root)
    assert file_copies.cleanup() == 0 and file_copies.cleanup(time.time() + 31 * 86400) == 1
    assert file_copies.recent() == [] and (root / "a.docx").exists()
    with pytest.raises(KeyError):
        file_copies.info(found["id"])


def test_too_many_copies(root, monkeypatch):
    monkeypatch.setattr(file_copies, "KEEP", 2)
    ids = [edited(root, new=f"thứ {number}")["id"] for number in range(3)]
    for number, copy_id in enumerate(ids):
        os.utime(file_copies.KEPT / copy_id, (time.time() - 100 + number,) * 2)
    assert file_copies.cleanup() == 1 and {found["id"] for found in file_copies.recent()} == set(ids[1:])



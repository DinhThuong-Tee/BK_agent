"""Renaming and moving files and folders of the computer (app/core/file_changes.py ``move``): any kind of file, over nothing,
all or none, undone without losing what was written in the file since."""
from __future__ import annotations

import ctypes
import os
import time

import pytest

from app.core import file_changes, files
from app.core.file_changes import ChangeError
from mcp_servers.services.computer_files import places
from tests.files.test_file_changes import hashes, held, plan, rel


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "Tài liệu"
    (place / "Cũ").mkdir(parents=True)
    (place / "a.md").write_text("một\n", encoding="utf-8")
    (place / "b.txt").write_text("hai\n", encoding="utf-8")
    (place / "de thi.pdf").write_bytes(b"%PDF\x00\x01")
    (place / "Cũ" / "c.docx").write_bytes(b"PK\x00")
    places.switch(True)
    return place


def move(path, to):
    return {"path": path, "action": "move", "to": to}


def names(place):
    return sorted(path.relative_to(place).as_posix() for path in place.rglob("*"))


def test_files_of_any_kind_are_moved_and_undone(root):
    before, there = hashes(root), names(root)
    ready = plan(root, "Sắp xếp", [move("de thi.pdf", "Giải tích/Đề thi/Đề 2023.pdf"), move("Cũ/c.docx", "c.docx"), move("a.md", "ghi chú.md")])
    assert names(root) == there  # a plan moves nothing
    assert [(file["path"], file["to"], file["lines"]) for file in rel(root, ready.card()["files"])] == [
        ("de thi.pdf", "Giải tích/Đề thi/Đề 2023.pdf", []), ("Cũ/c.docx", "c.docx", []), ("a.md", "ghi chú.md", [])]
    done = file_changes.apply(ready)
    assert names(root) == sorted(["Cũ", "Giải tích", "Giải tích/Đề thi", "Giải tích/Đề thi/Đề 2023.pdf", "b.txt", "c.docx", "ghi chú.md"])
    assert (root / "Giải tích/Đề thi/Đề 2023.pdf").read_bytes() == b"%PDF\x00\x01"
    assert rel(root, done["files"])[0] == {"path": "de thi.pdf", "action": "move", "added": 0, "removed": 0, "to": "Giải tích/Đề thi/Đề 2023.pdf"}
    assert file_changes.undo(done["id"])["state"] == "undone"
    assert hashes(root) == before and names(root) == there


def test_only_the_case_of_a_name_changes(root):
    done = file_changes.apply(plan(root, "Đổi tên", [move("a.md", "A.md")]))
    assert "A.md" in names(root) and "a.md" not in names(root) and rel(root, done["files"])[0]["to"] == "A.md"
    file_changes.undo(done["id"])
    assert "a.md" in names(root) and "A.md" not in names(root)


@pytest.mark.parametrize("change, why", [
    (move("a.md", "b.md/../../x.md"), "đầy đủ"), (move("a.md", "\\\\may\\chung\\x.md"), "đầy đủ"), (move("../a.md", "x.md"), "đầy đủ"), (move("a.md", "Q:/x.md"), "ổ «Q:»"),
    (move("a.md", "NUL.md"), "Windows"), (move("a.md", ".git/x.md"), "khóa"), (move("b.txt", "mật khẩu.txt"), "khóa"),
    (move("de thi.pdf", "DE THI 2.txt"), "đuôi tệp"), (move("b.txt", "b.bat"), "đuôi tệp"), (move("b.txt", "b.exe"), "tự chạy"),
    (move("chay.lnk", "x/chay.lnk"), "tự chạy"), (move("a.md", "a.md"), "đúng chỗ đó"), (move("a.md", "./a.md"), "đúng chỗ đó"),
    (move("de thi.pdf", "Cũ"), "Cũ/de thi.pdf"), (move("Cũ", "Cũ/Mới"), "vào chính nó"), (move("Cũ", "cũ/x/y"), "vào chính nó"), (move("a.md", "a.md/a.md"), "vào chính nó"),
    (move("Cũ", "Cũ"), "đúng chỗ đó"), (move("Cũ", ".git"), "khóa"), (move("Cũ", "../Mới"), "đầy đủ"), (move("Cũ", "a.md"), "Đã có tệp"),
    (move("Cũ", ""), "Tài liệu/Cũ"), (move("khong co.md", "x.md"), "Không có «"),
    (move("a.md", "[tên đã che].md"), "đã che"), (move("[tên đã che].md", "x.md"), "đã che"),
    ({"path": "a.md", "action": "move"}, "cần to"), ({"path": "a.md", "action": "delete", "to": "x.md"}, "Chỉ action move"),
])
def test_moves_that_are_refused(root, change, why):
    (root / "chay.lnk").write_bytes(b"L")
    before = hashes(root)
    with pytest.raises(ChangeError, match=why):
        plan(root, "Chuyển", [change])
    assert hashes(root) == before


def test_nothing_is_ever_moved_over(root):
    (root / "x.md").write_text("của sinh viên", encoding="utf-8")
    with pytest.raises(ChangeError, match="không chuyển đè"):
        plan(root, "Chuyển", [move("a.md", "X.md")])
    for twice in ([move("a.md", "y.md"), move("a.md", "z.md")], [move("a.md", "y.md"), {"path": "a.md", "action": "delete"}]):
        with pytest.raises(ChangeError, match="hai lần"):
            plan(root, "Chuyển", twice)
    ready = plan(root, "Chuyển", [move("b.txt", "z.txt"), move("a.md", "y.md")])
    (root / "y.md").write_text("vừa tạo", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="đã đổi"):
        file_changes.apply(ready)
    assert hashes(root) == before


def test_the_card_no_longer_stands_when_the_file_or_the_place_changed(root):
    changes = [move("a.md", "y.md")]
    mark = plan(root, "Chuyển", changes).mark
    assert plan(root, "Chuyển", changes).mark == mark != plan(root, "Chuyển", [move("a.md", "z.md")]).mark
    (root / "a.md").write_text("sinh viên vừa sửa", encoding="utf-8")
    assert plan(root, "Chuyển", changes).mark != mark


def test_thirty_moves_but_ten_deleted_files(root):
    for number in range(30):
        (root / f"{number}.txt").write_text("x", encoding="utf-8")
    done = file_changes.apply(plan(root, "Gom", [move(f"{number}.txt", f"Gom/{number}.txt") for number in range(30)]))
    assert len(list((root / "Gom").iterdir())) == 30
    file_changes.undo(done["id"])
    assert not (root / "Gom").exists()
    with pytest.raises(ChangeError, match="tối đa 10 tệp"):
        plan(root, "Xóa", [{"path": f"{number}.txt", "action": "delete"} for number in range(11)])


def test_undo_keeps_what_was_written_since_and_goes_over_nothing(root):
    done = file_changes.apply(plan(root, "Chuyển", [move("a.md", "moi/y.md"), move("b.txt", "moi/z.txt")]))
    (root / "moi" / "y.md").write_text("viết tiếp", encoding="utf-8")
    (root / "b.txt").write_text("tệp mới cùng tên", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="b.txt» đã có"):
        file_changes.undo(done["id"])
    assert hashes(root) == before
    (root / "b.txt").unlink()
    os.replace(root / "moi" / "z.txt", root / "b.txt")  # the student moved this one back
    file_changes.undo(done["id"])
    assert (root / "a.md").read_text(encoding="utf-8") == "viết tiếp" and not (root / "moi").exists()


def test_a_folder_goes_with_all_that_is_in_it(root):
    (root / "Cũ" / "sâu" / ".git").mkdir(parents=True)
    (root / "Cũ" / "sâu" / ".env").write_text("KEY=1", encoding="utf-8")
    before, there = hashes(root), names(root)
    ready = plan(root, "Sắp xếp", [move("Cũ", "Kỳ 1/Giải tích 1.2"), move("a.md", "Kỳ 1/a.md")])
    card = ready.card()["files"][0]
    assert (card["is_folder"], card["size"], card["lines"]) == (True, "2 tệp, 8 byte", []) and ".env" not in str(ready.card())
    assert names(root) == there
    done = file_changes.apply(ready)
    assert (root / "Kỳ 1/Giải tích 1.2/sâu/.env").read_text(encoding="utf-8") == "KEY=1" and not (root / "Cũ").exists()
    assert rel(root, done["files"])[0] == {"path": "Cũ", "action": "move", "added": 0, "removed": 0, "to": "Kỳ 1/Giải tích 1.2", "is_folder": True}
    (root / "Kỳ 1/Giải tích 1.2/c.docx").write_bytes(b"later")
    (root / "Kỳ 1/Giải tích 1.2/moi.txt").write_text("thêm sau", encoding="utf-8")
    file_changes.undo(done["id"])
    assert (root / "Cũ/c.docx").read_bytes() == b"later" and (root / "Cũ/moi.txt").exists() and not (root / "Kỳ 1").exists()
    (root / "Cũ/moi.txt").unlink()
    (root / "Cũ/c.docx").write_bytes(b"PK\x00")
    assert hashes(root) == before and names(root) == there


def test_only_the_case_of_a_folder_changes_and_an_empty_one_moves(root):
    (root / "Rỗng").mkdir()
    ready = plan(root, "Đổi tên", [move("Cũ", "CŨ"), move("Rỗng", "CÓ/Rỗng")])
    assert ready.card()["files"][1]["size"] == "trống"
    done = file_changes.apply(ready)
    assert {"CŨ", "CŨ/c.docx", "CÓ/Rỗng"} <= set(names(root)) and "Cũ" not in names(root)
    file_changes.undo(done["id"])
    assert {"Cũ", "Rỗng"} <= set(names(root)) and "CÓ" not in names(root)


def test_a_folder_and_what_is_in_it_are_not_changed_together(root):
    for other in (move("Cũ/c.docx", "c.docx"), {"path": "Cũ/c.docx", "action": "delete"}, move("a.md", "mới/a.md")):
        for changes in ([move("Cũ", "Mới"), other], [other, move("Cũ", "Mới")]):
            with pytest.raises(ChangeError, match="nằm trong nhau"):
                plan(root, "Chuyển", changes)
    plan(root, "Chuyển", [move("Cũ", "Mới"), move("a.md", "Mới 2/a.md")])  # only the start of the name is the same


def test_a_folder_is_not_merged_and_not_moved_when_another_took_its_place(root):
    (root / "Có").mkdir()
    with pytest.raises(ChangeError, match="ví dụ .*Tài liệu/Có/Cũ"):
        plan(root, "Chuyển", [move("Cũ", "có")])
    ready = plan(root, "Chuyển", [move("Cũ", "Mới")])
    (root / "Cũ" / "them.txt").write_text("x", encoding="utf-8")  # it goes along: the card said the whole folder
    assert plan(root, "Chuyển", [move("Cũ", "Mới")]).mark == ready.mark
    (root / "Cũ").rename(root / "Khác")
    (root / "Cũ").mkdir()
    with pytest.raises(ChangeError, match="đã đổi"):
        file_changes.apply(ready)
    done = file_changes.apply(plan(root, "Chuyển", [move("Khác", "Mới")]))
    (root / "Khác").mkdir()
    with pytest.raises(ChangeError, match="Khác» đã có"):
        file_changes.undo(done["id"])
    assert (root / "Mới" / "c.docx").exists()


def test_a_folder_named_like_a_secret_file_can_come_back(root):
    (root / "tokens").mkdir()
    done = file_changes.apply(plan(root, "Chuyển", [move("tokens", "Từ vựng"), move("Cũ", "passwords")]))
    file_changes.undo(done["id"])
    assert (root / "tokens").is_dir() and (root / "Cũ" / "c.docx").exists()


def test_a_folder_with_a_file_open_moves_nothing_and_does_not_wait_long(root):
    there, handle = names(root), held(root / "Cũ" / "c.docx")
    started = time.monotonic()
    try:
        with pytest.raises(ChangeError, match="có tệp trong đó đang mở"):
            file_changes.apply(plan(root, "Chuyển", [move("a.md", "moi/y.md"), move("Cũ", "moi/Cũ")]))
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert names(root) == there and time.monotonic() - started < 6


def test_counting_a_folder_does_not_follow_a_link(root, tmp_path):
    import _winapi

    (tmp_path / "ngoai").mkdir()
    (tmp_path / "ngoai" / "x.txt").write_text("x" * 5000, encoding="utf-8")
    _winapi.CreateJunction(str(tmp_path / "ngoai"), str(root / "Cũ" / "link"))
    done = file_changes.apply(plan(root, "Chuyển", [move("Cũ", "Mới")]))
    assert plan(root, "Chuyển", [move("Mới", "Cũ")]).card()["files"][0]["size"] == "1 tệp, 3 byte"
    file_changes.undo(done["id"])
    assert (tmp_path / "ngoai" / "x.txt").exists() and (root / "Cũ" / "link" / "x.txt").exists()


def test_undo_when_the_moved_file_is_gone(root):
    done = file_changes.apply(plan(root, "Chuyển", [move("a.md", "y.md")]))
    (root / "y.md").unlink()
    with pytest.raises(ChangeError, match="không còn thấy «.*y.md»"):
        file_changes.undo(done["id"])


def test_a_file_open_in_another_program_moves_none(root, monkeypatch):
    monkeypatch.setattr(files, "FILE_WAIT", 0.1)
    there, handle = names(root), held(root / "de thi.pdf")
    try:
        with pytest.raises(ChangeError, match="Không tệp nào bị đổi"):
            file_changes.apply(plan(root, "Chuyển", [move("a.md", "moi/y.md"), move("de thi.pdf", "moi/x.pdf")]))
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert names(root) == there and file_changes.recent() == []


def test_the_app_closed_while_moving_can_still_be_undone(root, monkeypatch):
    there, real = names(root), file_changes._put

    def stop(step, made):
        if step.path.endswith("b.txt"):
            raise KeyboardInterrupt
        real(step, made)

    monkeypatch.setattr(file_changes, "_put", stop)
    with pytest.raises(KeyboardInterrupt):
        file_changes.apply(plan(root, "Chuyển", [move("a.md", "y.md"), move("b.txt", "z.txt")]))
    monkeypatch.setattr(file_changes, "_put", real)
    assert file_changes.undo(file_changes.recent()[0]["id"])["state"] == "undone"
    assert names(root) == there


def test_a_folder_that_became_a_link_is_not_moved_through(root, tmp_path):
    import _winapi

    done = file_changes.apply(plan(root, "Chuyển", [move("a.md", "sub/a.md")]))
    outside = tmp_path / "ngoai"
    (root / "sub").rename(outside)
    _winapi.CreateJunction(str(outside), str(root / "sub"))
    for act in (lambda: file_changes.undo(done["id"]), lambda: plan(root, "Chuyển", [move("b.txt", "sub/b.txt")])):
        with pytest.raises(ChangeError, match="liên kết"):
            act()
    assert [path.name for path in outside.iterdir()] == ["a.md"]


def test_a_masked_name_stands_for_one_file_only(root):
    """What the model is given instead of a person's name in a file name (app/core/pii.py)."""
    (root / "Nguyễn Văn An").mkdir()
    (root / "Nguyễn Văn An" / "20229999.pdf").write_bytes(b"x")
    ready = plan(root, "Chuyển", [move("[tên đã che]/[mã định danh đã che].pdf", "Nộp/[mã định danh đã che].pdf")])
    assert [(file["path"], file["to"]) for file in rel(root, ready.card()["files"])] == [("Nguyễn Văn An/20229999.pdf", "Nộp/20229999.pdf")]
    assert plan(root, "Chuyển", [move("a.md", "[tên đã che]/a.md")]).files[0].to.endswith("/Nguyễn Văn An/a.md")
    (root / "Trần Thị Bình").mkdir()
    with pytest.raises(ChangeError, match="đúng một"):
        plan(root, "Chuyển", [move("a.md", "[tên đã che]/a.md")])


def test_a_secret_file_is_not_moved(root):
    (root / "id_rsa").write_text("x", encoding="utf-8")
    with pytest.raises(ChangeError, match="khóa"):
        plan(root, "Chuyển", [move("id_rsa", "ghi chu")])


def test_the_folders_windows_and_programs_need_stay_where_they_are(root, monkeypatch):
    (root / "Documents" / "bai-tap").mkdir(parents=True)
    (root / "Chua" / "app" / "data").mkdir(parents=True)
    monkeypatch.setattr(places, "known", lambda: [root / "Documents"])
    monkeypatch.setattr(places, "closed", lambda: [root / "Chua" / "app"])
    for path in ("Documents", "Chua"):  # one of the student's own folders, and one that holds a closed place
        with pytest.raises(ChangeError, match="thư mục riêng của Windows"):
            plan(root, "Chuyển", [move(path, "Mới")])
    with pytest.raises(ChangeError, match="không vào"):
        plan(root, "Chuyển", [move("Chua/app/data", "Mới")])
    plan(root, "Chuyển", [move("Documents/bai-tap", "Mới")])


def test_nothing_moves_to_another_drive(root, monkeypatch):
    monkeypatch.setattr(places, "drives", lambda: [str(root)[0].upper(), "T"])
    monkeypatch.setattr(places, "refusal", lambda path: None)
    if str(root)[0].upper() == "T" or not os.path.isdir("T:/"):
        pytest.skip("needs a second drive")
    with pytest.raises(ChangeError, match="cùng một ổ đĩa"):
        file_changes.plan("Chuyển", [{"path": str(root / "a.md"), "action": "move", "to": "T:/khong-co-that/a.md"}])

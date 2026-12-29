"""Changes to the student's files: shown whole, all or none, never over a newer file, undone (app/core/file_changes.py)."""
from __future__ import annotations

import ctypes
import hashlib
import os
import time

import pytest

from app.core import changed_lines, file_changes, files, recycle_bin
from app.core.file_changes import ChangeError
from mcp_servers.services.work_folder import folder


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "Bài tập"
    place.mkdir()
    (place / "a.md").write_bytes("# Tuần 1\r\nmột\r\nhai\r\nba\r\n".encode("utf-8"))
    (place / "b.txt").write_bytes(b"\xef\xbb\xbf" + "xin chào\n".encode("utf-8"))
    (place / "c.txt").write_bytes(b"\xff\xfe" + "điểm: 7\r\n".encode("utf-16-le"))
    folder.choose(place)
    return place


def edit(path, *pairs):
    return {"path": path, "action": "edit", "edits": [{"old": old, "new": new} for old, new in pairs]}


def create(path, content):
    return {"path": path, "action": "create", "content": content}


def hashes(place):
    return {str(path.relative_to(place)): hashlib.sha256(path.read_bytes()).hexdigest() for path in place.rglob("*") if path.is_file()}


def test_three_files_changed_then_undone_are_as_at_the_start(root):
    before = hashes(root)
    ready = file_changes.plan("Sửa", [edit("a.md", ("một\nhai", "MỘT\nthêm\nhai")), edit("c.txt", ("7", "8")), {"path": "b.txt", "action": "delete"},
                                      create("moi/tuan 2/d.md", "nội dung\n")])
    assert hashes(root) == before  # a plan writes nothing
    done = file_changes.apply(ready)
    assert (root / "a.md").read_bytes() == "# Tuần 1\r\nMỘT\r\nthêm\r\nhai\r\nba\r\n".encode("utf-8")  # its own line ends
    assert (root / "c.txt").read_bytes() == b"\xff\xfe" + "điểm: 8\r\n".encode("utf-16-le")
    assert not (root / "b.txt").exists() and (root / "moi" / "tuan 2" / "d.md").read_text(encoding="utf-8") == "nội dung\n"
    assert [(file["path"], file["action"], file["added"], file["removed"]) for file in done["files"]] == [
        ("a.md", "edit", 2, 1), ("c.txt", "edit", 1, 1), ("b.txt", "delete", 0, 0), ("moi/tuan 2/d.md", "create", 1, 0)]
    assert not list(root.rglob(".bk-agent-*"))
    assert file_changes.undo(done["id"])["state"] == "undone"
    assert hashes(root) == before and not (root / "moi").exists()
    assert file_changes.undo(done["id"])["state"] == "undone" and hashes(root) == before  # asked twice
    assert file_changes.recent()[0]["id"] == done["id"]


def test_the_card_has_every_changed_line(root):
    (root / "dai.txt").write_text("\n".join(f"dòng {n}" for n in range(1, 101)), encoding="utf-8")
    card = file_changes.plan("Sửa", [edit("dai.txt", ("dòng 20\n", "dòng hai mươi\n"), ("dòng 80\n", ""))]).card()["files"][0]
    shown = [(line["kind"], line["text"], line["old"], line["new"]) for line in card["lines"]]
    assert shown == [("gap", "", None, None), *[("same", f"dòng {n}", n, n) for n in (17, 18, 19)], ("del", "dòng 20", 20, None),
                     ("add", "dòng hai mươi", None, 20), *[("same", f"dòng {n}", n, n) for n in (21, 22, 23)], ("gap", "", None, None),
                     *[("same", f"dòng {n}", n, n) for n in (77, 78, 79)], ("del", "dòng 80", 80, None),
                     *[("same", f"dòng {n}", n, n - 1) for n in (81, 82, 83)], ("gap", "", None, None)]
    assert (card["added"], card["removed"]) == (1, 2)


def test_the_shown_lines_make_the_new_file(root):
    """The lines on the card and the bytes written are made separately: on random edits they must agree."""
    import random

    for seed in range(300):
        chance = random.Random(seed)
        text = "".join(chance.choice("ab\n") for _ in range(40))
        cuts = sorted(chance.sample(range(41), 6))
        spans = [(start, end, "".join(chance.choice("xy\n") for _ in range(chance.randrange(4)))) for start, end in zip(cuts[::2], cuts[1::2])]
        new = changed_lines.spliced(text, spans, 0, len(text))
        a, b = changed_lines.split(text), changed_lines.split(new)
        at_old = at_new = 0
        for kind, a1, a2, b1, b2 in changed_lines.codes(text, new, spans):
            assert (a1, b1) == (at_old, at_new)
            assert kind != "equal" or a[a1:a2] == b[b1:b2], (text, spans)
            at_old, at_new = a2, b2
        assert (at_old, at_new) == (len(a), len(b)), (text, spans)
        lines = changed_lines.changed_lines(text, new, spans)
        for line in lines:
            assert line["old"] is None or a[line["old"] - 1].rstrip("\n") == line["text"]
            assert line["new"] is None or b[line["new"] - 1].rstrip("\n") == line["text"]


def test_a_large_file_is_planned_quickly(root):
    lines = [f"{n % 7}" for n in range(150_000)]
    lines[10], lines[149_000] = "đầu", "cuối"
    (root / "to.csv").write_text("\n".join(lines), encoding="utf-8")
    started = time.monotonic()
    card = file_changes.plan("Sửa", [edit("to.csv", ("đầu", "ĐẦU"), ("cuối", "CUỐI"))]).card()["files"][0]
    assert (card["added"], card["removed"]) == (2, 2) and time.monotonic() - started < 3


@pytest.mark.parametrize("change, why", [
    (edit("a.md", ("bốn", "x")), "không có trong tệp"),
    (edit("a.md", ("a", "x")), "không có trong tệp|có ở"),
    (edit("a.md", ("\n", "x")), "có ở 4 chỗ"),
    (edit("a.md", ("một", "một")), "không đổi gì"),
    (edit("a.md", ("một", "[tên đã che]")), "đã che"),
    (edit("a.md", ("[số điện thoại đã che]", "x")), "đã che"),
    (edit("a.md", ("một", "[BK-Agent đã chặn một dòng của dữ liệu này: x]")), "đã che"),
    (create("x.txt", "Mật khẩu: [bí mật đã che]"), "đã che"),
    (create("x.txt", "[đã che: khóa bí mật]"), "đã che"),
    (create("x.txt", "-----BEGIN PRIVATE KEY-----"), "khóa"),
    (create("a.md", "x"), "Đã có"),
    (create("A.MD", "x"), "Đã có"),
    (create("x.docx", "x"), "không phải tệp chữ"),
    (create("x.lnk", "x"), "tự chạy"), (create("desktop.ini", "x"), "tự chạy"), (create("sub/x.url", "x"), "tự chạy"),
    (create(".env", "x"), "khóa"), (create(".git/hooks/pre-commit", "x"), "khóa"),
    (create("../x.txt", "x"), "tương đối"), (create("C:\\x.txt", "x"), "tương đối"), (create("NUL", "x"), "Windows"),
    (create("a.md:an", "x"), "tương đối"),
    ({"path": "a.md", "action": "create"}, "Đã có"), ({"path": "x.md", "action": "create"}, "cần content"),
    ({"path": "a.md", "action": "edit"}, "cần edits"),
    ({"path": "", "action": "delete"}, "một tệp"), ({"path": "khong-co.txt", "action": "delete"}, "Không có tệp"),
])
def test_changes_that_are_refused(root, change, why):
    before = hashes(root)
    with pytest.raises(ChangeError, match=why):
        file_changes.plan("Sửa", [change])
    assert hashes(root) == before


def test_other_refusals(root):
    (root / "thu-muc").mkdir()
    (root / "cu.txt").write_bytes("Điểm".encode("cp1258", "replace") + b"\xd0i\xea")
    (root / "nhi-phan.dat").write_bytes(b"\x00\x01")
    (root / "mot-dong.js").write_text("a" * 5000 + "Z", encoding="utf-8")
    for change, why in ((edit("cu.txt", ("i", "x")), "UTF-8"), (edit("nhi-phan.dat", ("i", "x")), "không phải tệp chữ"),
                        (edit("mot-dong.js", ("Z", "Y")), "không hiện đủ"), ({"path": "thu-muc", "action": "delete"}, "là thư mục"),
                        (create("x.txt", "a" * 8001), "tối đa 8000")):
        with pytest.raises(ChangeError, match=why):
            file_changes.plan("Sửa", [change])
    with pytest.raises(ChangeError, match="hai lần"):
        file_changes.plan("Sửa", [edit("a.md", ("một", "x")), edit("A.md", ("hai", "x"))])
    folder.clear()
    with pytest.raises(ChangeError, match="Chưa có thư mục"):
        file_changes.plan("Sửa", [create("x.txt", "x")])


def test_a_file_that_changed_is_never_written_over(root):
    ready = file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), edit("a.md", ("một", "MỘT"))])
    mark = ready.mark
    (root / "a.md").write_text("sinh viên vừa sửa: một", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="đã đổi"):
        file_changes.apply(ready)
    assert hashes(root) == before and file_changes.recent() == []
    assert file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), edit("a.md", ("một", "MỘT"))]).mark != mark
    # a file that appeared where one was to be created
    ready = file_changes.plan("Tạo", [create("moi.txt", "x")])
    (root / "moi.txt").write_text("của sinh viên", encoding="utf-8")
    with pytest.raises(ChangeError):
        file_changes.apply(ready)
    assert (root / "moi.txt").read_text(encoding="utf-8") == "của sinh viên"


def test_a_folder_that_became_a_link_is_not_written_through(root, tmp_path):
    import _winapi

    (root / "sub").mkdir()
    (root / "sub" / "x.txt").write_text("một", encoding="utf-8")
    done = file_changes.apply(file_changes.plan("Sửa", [edit("sub/x.txt", ("một", "hai"))]))
    outside = tmp_path / "ngoai"
    (root / "sub").rename(outside)
    _winapi.CreateJunction(str(outside), str(root / "sub"))
    with pytest.raises(ChangeError, match="liên kết"):
        file_changes.undo(done["id"])
    assert (outside / "x.txt").read_text(encoding="utf-8") == "hai"


def test_undo_never_writes_over_later_work(root):
    done = file_changes.apply(file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), edit("a.md", ("một", "MỘT"))]))
    (root / "a.md").write_text("sửa tiếp", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="đã được sửa sau đó"):
        file_changes.undo(done["id"])
    assert hashes(root) == before and file_changes.recent()[0]["state"] == "done"
    for bad in ("khong-co", "../../x", "0" * 16, ""):
        with pytest.raises(KeyError):
            file_changes.undo(bad)


def held(path):
    """The file open as Word opens it: nobody else may write or delete it."""
    handle = ctypes.windll.kernel32.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)  # GENERIC_READ, share read only
    assert handle not in (0, -1)
    return handle


def test_a_file_open_in_another_program_leaves_every_file_as_it_was(root, monkeypatch):
    monkeypatch.setattr(files, "FILE_WAIT", 0.1)
    before = hashes(root)
    ready = file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), create("moi/x.txt", "x"), edit("a.md", ("một", "MỘT"))])
    handle = held(root / "a.md")
    try:
        with pytest.raises(ChangeError, match="Không tệp nào bị đổi"):
            file_changes.apply(ready)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert hashes(root) == before and not (root / "moi").exists() and file_changes.recent() == []
    assert not list(file_changes.KEPT.iterdir())
    done = file_changes.apply(ready)  # closed: the same plan goes through
    handle = held(root / "a.md")
    try:
        with pytest.raises(ChangeError):
            file_changes.undo(done["id"])
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert (root / "b.txt").read_text(encoding="utf-8-sig") == "xin CHÀO\n"
    file_changes.undo(done["id"])
    assert hashes(root) == before


def test_the_app_closed_while_writing_can_still_be_undone(root, monkeypatch):
    before = hashes(root)
    ready = file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), edit("a.md", ("một", "MỘT"))])
    real = file_changes._put

    def stop(step, made):
        if step.path == "a.md":
            raise KeyboardInterrupt
        real(step, made)

    monkeypatch.setattr(file_changes, "_put", stop)
    with pytest.raises(KeyboardInterrupt):
        file_changes.apply(ready)
    monkeypatch.setattr(file_changes, "_put", real)
    left = file_changes.recent()[0]
    assert left["state"] == "writing" and hashes(root) != before
    file_changes.undo(left["id"])
    assert hashes(root) == before


def test_a_failure_that_cannot_be_put_back_keeps_the_copies(root, monkeypatch):
    before = hashes(root)
    ready = file_changes.plan("Sửa", [edit("b.txt", ("chào", "CHÀO")), edit("a.md", ("một", "MỘT"))])
    real, calls = file_changes._put, []

    def fail(step, made):
        calls.append(step.path)
        if len(calls) > 1:
            raise PermissionError
        real(step, made)

    monkeypatch.setattr(file_changes, "_put", fail)
    with pytest.raises(file_changes.HalfDone, match="b.txt"):
        file_changes.apply(ready)
    monkeypatch.setattr(file_changes, "_put", real)
    file_changes.undo(file_changes.recent()[0]["id"])
    assert hashes(root) == before


def test_a_long_path_and_a_csv_for_excel(root):
    path = "/".join(["thu-muc-rat-dai-" + "x" * 40] * 6) + "/diem.csv"
    done = file_changes.apply(file_changes.plan("Tạo", [create(path, "Môn,Điểm\nGiải tích,8\n")]))
    with open("\\\\?\\" + str(root) + "\\" + path.replace("/", "\\"), "rb") as file:
        assert file.read().startswith(b"\xef\xbb\xbfM")
    file_changes.undo(done["id"])
    assert not (root / path.split("/")[0]).exists()


def test_a_file_to_delete_goes_to_the_recycle_bin(root, monkeypatch):
    asked = []
    monkeypatch.setattr(recycle_bin, "recycle", lambda path: asked.append(path) or os.remove(path) or True)
    done = file_changes.apply(file_changes.plan("Xóa", [{"path": "b.txt", "action": "delete"}]))
    assert len(asked) == 1 and asked[0].endswith("b.txt") and not (root / "b.txt").exists()
    file_changes.undo(done["id"])
    assert (root / "b.txt").read_text(encoding="utf-8-sig") == "xin chào\n"


def test_old_copies_go(root):
    done = file_changes.apply(file_changes.plan("Tạo", [create("1.txt", "x")]))
    assert file_changes.cleanup() == 0
    assert file_changes.cleanup(time.time() + 31 * 86400) == 1 and file_changes.recent() == []
    with pytest.raises(KeyError):
        file_changes.undo(done["id"])
    assert (root / "1.txt").exists()

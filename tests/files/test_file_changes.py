"""Files deleted, and every kind of change undone: all or none, never over a newer file (app/core/file_changes.py). Moves:
test_file_moves.py."""
from __future__ import annotations

import ctypes
import hashlib
import json
import os
import time

import pytest

from app.core import file_changes, files, recycle_bin
from app.core.file_changes import ChangeError
from mcp_servers.services.computer_files import places


@pytest.fixture
def root(tmp_path):
    place = tmp_path / "Bài tập"
    place.mkdir()
    (place / "a.md").write_bytes("# Tuần 1\r\nmột\r\n".encode("utf-8"))
    (place / "b.txt").write_bytes(b"\xef\xbb\xbf" + "xin chào\n".encode("utf-8"))
    places.switch(True)
    return place


def _base(root):
    return places.real(root).replace("\\", "/")


def plan(root, summary, changes):
    """``file_changes.plan`` of changes whose paths are written from ``root``."""
    full = lambda path: path if path[1:2] == ":" or path.startswith("\\\\") else f"{_base(root)}/{path}".rstrip("/")
    return file_changes.plan(summary, [{**change, **{key: full(change[key]) for key in ("path", "to") if key in change}} for change in changes])


def rel(root, shown):
    """The files of a card or a record with their paths from ``root``."""
    return [{**file, **{key: file[key].removeprefix(_base(root) + "/") for key in ("path", "to") if file.get(key)}} for file in shown]


def delete(path):
    return {"path": path, "action": "delete"}


def hashes(place):
    return {str(path.relative_to(place)): hashlib.sha256(path.read_bytes()).hexdigest() for path in place.rglob("*") if path.is_file()}


def held(path):
    """The file open as Word opens it: nobody else may write or delete it."""
    handle = ctypes.windll.kernel32.CreateFileW(str(path), 0x80000000, 1, None, 3, 0, None)  # GENERIC_READ, share read only
    assert handle not in (0, -1)
    return handle


def test_files_are_deleted_and_come_back(root):
    before = hashes(root)
    ready = plan(root, "Xóa", [delete("a.md"), delete("b.txt")])
    assert hashes(root) == before  # a plan changes nothing
    assert [(file["path"], file["size"], file["lines"]) for file in rel(root, ready.card()["files"])] == [("a.md", "19 byte", []), ("b.txt", "13 byte", [])]
    done = file_changes.apply(ready)
    assert hashes(root) == {} and [file["action"] for file in done["files"]] == ["delete", "delete"]
    assert file_changes.undo(done["id"])["state"] == "undone" and hashes(root) == before
    assert file_changes.undo(done["id"])["state"] == "undone" and hashes(root) == before  # asked twice
    assert file_changes.recent()[0]["id"] == done["id"]


def test_what_is_in_a_file_cannot_be_changed(root):
    """The owner, 2026-12-30: an edit is an edited copy (file_copies.py). No action here opens a file to write in it."""
    from app.core.mcp import server_link
    actions = server_link.manifests()["draft_file_changes"]["inputSchema"]["properties"]["changes"]["items"]["properties"]["action"]["enum"]
    assert actions == ["move", "delete"]


@pytest.mark.parametrize("change, why", [
    (delete("../x.txt"), "đầy đủ"), (delete("a.md:an"), "đầy đủ"), (delete("NUL"), "Windows"), (delete(".env"), "khóa"),
    (delete(""), "là thư mục"), (delete("khong-co.txt"), "Không có «"), (delete("thu-muc"), "là thư mục")])
def test_changes_that_are_refused(root, change, why):
    (root / "thu-muc").mkdir()
    before = hashes(root)
    with pytest.raises(ChangeError, match=why):
        plan(root, "Xóa", [change])
    assert hashes(root) == before


def test_nothing_is_planned_while_the_switch_is_off(root):
    places.switch(False)
    with pytest.raises(ChangeError, match="chưa được phép"):
        plan(root, "Xóa", [delete("a.md")])


def test_a_file_that_changed_is_not_deleted(root):
    ready = plan(root, "Xóa", [delete("b.txt"), delete("a.md")])
    (root / "a.md").write_text("sinh viên vừa sửa", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="đã đổi"):
        file_changes.apply(ready)
    assert hashes(root) == before and file_changes.recent() == []
    assert plan(root, "Xóa", [delete("b.txt"), delete("a.md")]).mark != ready.mark


def test_undo_never_writes_over_later_work(root):
    done = file_changes.apply(plan(root, "Xóa", [delete("b.txt"), delete("a.md")]))
    (root / "a.md").write_text("tệp mới cùng tên", encoding="utf-8")
    before = hashes(root)
    with pytest.raises(ChangeError, match="đã được sửa sau đó"):
        file_changes.undo(done["id"])
    assert hashes(root) == before and file_changes.recent()[0]["state"] == "done"
    for bad in ("khong-co", "../../x", "0" * 16, ""):
        with pytest.raises(KeyError):
            file_changes.undo(bad)


def test_a_file_open_in_another_program_leaves_every_file_as_it_was(root, monkeypatch):
    monkeypatch.setattr(files, "FILE_WAIT", 0.1)
    before = hashes(root)
    ready = plan(root, "Xóa", [delete("b.txt"), delete("a.md")])
    handle = held(root / "a.md")
    try:
        with pytest.raises(ChangeError, match="Không tệp nào bị đổi"):
            file_changes.apply(ready)
    finally:
        ctypes.windll.kernel32.CloseHandle(handle)
    assert hashes(root) == before and file_changes.recent() == [] and not list(file_changes.KEPT.iterdir())
    file_changes.undo(file_changes.apply(ready)["id"])  # closed: the same plan goes through
    assert hashes(root) == before


def test_a_failure_that_cannot_be_put_back_keeps_the_copies(root, monkeypatch):
    before = hashes(root)
    ready = plan(root, "Xóa", [delete("b.txt"), delete("a.md")])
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


def test_a_file_to_delete_goes_to_the_recycle_bin(root, monkeypatch):
    asked = []
    monkeypatch.setattr(recycle_bin, "recycle", lambda path: asked.append(path) or os.remove(path) or True)
    done = file_changes.apply(plan(root, "Xóa", [delete("b.txt")]))
    assert len(asked) == 1 and asked[0].endswith("b.txt") and not (root / "b.txt").exists()
    file_changes.undo(done["id"])
    assert (root / "b.txt").read_text(encoding="utf-8-sig") == "xin chào\n"


def test_old_copies_go(root):
    done = file_changes.apply(plan(root, "Xóa", [delete("b.txt")]))
    assert file_changes.cleanup() == 0
    assert file_changes.cleanup(time.time() + 31 * 86400) == 1 and file_changes.recent() == []
    with pytest.raises(KeyError):
        file_changes.undo(done["id"])


def test_what_was_written_before_2026_12_30_is_still_undone(root):
    """Then the agent edited and created files in one chosen folder, and the record had paths from it."""
    digest = lambda data: hashlib.sha256(data).hexdigest()
    old, new = b"cu\n", (root / "a.md").read_bytes()
    (root / "sub").mkdir()
    (root / "sub" / "moi.txt").write_bytes(b"x")
    kept = file_changes.KEPT / "0123456789abcdef"
    kept.mkdir(parents=True)
    (kept / "0.old").write_bytes(old)
    record = {"id": kept.name, "at": time.time(), "folder": places.real(root), "summary": "Sửa", "state": "done", "made": [str(root / "sub")], "files": [
        {"path": "a.md", "action": "edit", "added": 1, "removed": 1, "target": str(root / "a.md"), "before": digest(old), "after": digest(new)},
        {"path": "sub/moi.txt", "action": "create", "added": 1, "removed": 0, "target": str(root / "sub" / "moi.txt"), "before": "", "after": digest(b"x")}]}
    (kept / "record.json").write_text(json.dumps(record), encoding="utf-8")
    assert file_changes.recent()[0]["files"][0]["path"] == f"{_base(root)}/a.md"
    assert file_changes.undo(kept.name)["state"] == "undone"
    assert (root / "a.md").read_bytes() == old and not (root / "sub").exists()

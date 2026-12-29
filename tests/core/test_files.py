"""app/core/files.py: a rename Windows refuses for a moment is tried again."""
from __future__ import annotations

import os
import re
from pathlib import Path

import pytest

from app.core import files

ROOT = Path(__file__).resolve().parents[2]
NT = pytest.mark.skipif(os.name != "nt", reason="only Windows refuses to rename an open file")


def refusing(monkeypatch, times: int) -> list:
    """os.replace that is refused ``times`` times, as while an antivirus reads the files."""
    real, calls = os.replace, []

    def replace(source, target):
        calls.append(source)
        if len(calls) <= times:
            raise PermissionError(13, "Access is denied")
        real(source, target)

    monkeypatch.setattr(files.os, "replace", replace)
    monkeypatch.setattr(files, "PAUSE", 0.001)
    return calls


@NT
def test_a_refused_rename_is_tried_again(tmp_path, monkeypatch):
    calls = refusing(monkeypatch, 3)
    (tmp_path / "new").mkdir()
    (tmp_path / "new" / "a.txt").write_text("a")
    files.put_in_place(tmp_path / "new", tmp_path / "place")
    assert (tmp_path / "place" / "a.txt").read_text() == "a" and not (tmp_path / "new").exists() and len(calls) == 4


def test_a_file_that_stays_open_is_given_up(tmp_path, monkeypatch):
    refusing(monkeypatch, 10**9)
    monkeypatch.setattr(files, "FILE_WAIT", 0.02)
    (tmp_path / "new").write_text("new")
    (tmp_path / "old").write_text("old")
    with pytest.raises(PermissionError):
        files.put_in_place(tmp_path / "new", tmp_path / "old")
    assert (tmp_path / "old").read_text() == "old"


def test_a_file_replaces_the_old_one_and_a_folder_never_does(tmp_path):
    (tmp_path / "new").write_text("new")
    (tmp_path / "old").write_text("old")
    files.put_in_place(tmp_path / "new", tmp_path / "old")
    assert (tmp_path / "old").read_text() == "new"
    (tmp_path / "one").mkdir()
    (tmp_path / "two").mkdir()
    with pytest.raises(FileExistsError):  # at once: waiting would not help
        files.put_in_place(tmp_path / "one", tmp_path / "two")


def test_a_new_file_never_goes_over_one_that_appeared(tmp_path):
    (tmp_path / "new").write_text("new")
    (tmp_path / "there").write_text("student's")
    with pytest.raises(FileExistsError):
        files.put_in_place(tmp_path / "new", tmp_path / "there", new=True)
    assert (tmp_path / "there").read_text() == "student's"
    files.put_in_place(tmp_path / "new", tmp_path / "free", new=True)
    assert (tmp_path / "free").read_text() == "new"


def test_every_rename_of_the_app_waits():
    own = {"app/core/files.py", "app/skill_runtime/custom_skills/sandbox_worker.py"}  # the worker imports no app module
    found = [path.relative_to(ROOT).as_posix() for folder in ("app", "desktop", "mcp_servers") for path in (ROOT / folder).rglob("*.py")
             if "tests" not in path.parts and "node_modules" not in path.parts and "scripts" not in path.parts
             and re.search(r"\bos\.(replace|rename)\(|\.rename\(", path.read_text(encoding="utf-8"))]
    assert sorted(set(found) - own) == [], "dùng app.core.files.put_in_place"


def test_another_case_of_the_same_name_is_no_other_file(tmp_path):
    (tmp_path / "cu").mkdir()
    (tmp_path / "a.txt").write_text("a", encoding="utf-8")
    files.put_in_place(tmp_path / "cu", tmp_path / "CU", new=True)
    files.put_in_place(tmp_path / "a.txt", tmp_path / "A.txt", new=True)
    assert {"A.txt", "CU"} <= {path.name for path in tmp_path.iterdir()}
    with pytest.raises(FileExistsError):
        files.put_in_place(tmp_path / "CU", tmp_path / "CU")

"""Which folder the agent may work in (mcp_servers/services/work_folder/folder.py; docs/work_folder.md)."""
from __future__ import annotations

import importlib
import json
import os
import sys
from pathlib import Path

import pytest

from mcp_servers.core import owner_data
from mcp_servers.services.work_folder import folder

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows folders")


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A Windows drive in miniature, with the real rules (tests/conftest.py switches them off)."""
    places = {name: tmp_path / "C" / name for name in ("Windows", "Program Files", "Program Files (x86)", "ProgramData")}
    home = tmp_path / "C" / "Users" / "an"
    for path in (*places.values(), home / "AppData" / "Local", home / "AppData" / "Roaming", home / "Documents" / "bai-tap",
                 home / ".ssh" / "keys", tmp_path / "C" / "Users" / "Public", tmp_path / "D" / "mon-hoc", tmp_path / "app" / "data"):
        path.mkdir(parents=True)
    for name, place in (("SystemRoot", "Windows"), ("ProgramFiles", "Program Files"), ("ProgramW6432", "Program Files"),
                        ("ProgramFiles(x86)", "Program Files (x86)"), ("ProgramData", "ProgramData")):
        monkeypatch.setenv(name, str(places[place]))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setenv("PUBLIC", str(tmp_path / "C" / "Users" / "Public"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    fresh = importlib.util.module_from_spec(importlib.util.find_spec(folder.__name__))
    fresh.__spec__.loader.exec_module(fresh)
    monkeypatch.setattr(fresh, "SETTING", tmp_path / "setting" / "work-folder.json")
    monkeypatch.setattr(fresh, "HOME", tmp_path / "app")
    monkeypatch.setattr(fresh, "PROGRAM", tmp_path / "app")
    fresh.root, fresh.home = tmp_path, home
    return fresh


def test_a_folder_of_the_student_is_taken_and_read_again_at_each_call(machine):
    for path in (machine.home / "Documents" / "bai-tap", machine.home / "Documents", machine.root / "D" / "mon-hoc"):
        assert machine.refusal(path) is None, path
    kept = machine.choose(machine.home / "Documents" / "bai-tap")
    assert machine.current() == Path(kept) and machine.chosen() == kept
    machine.SETTING.write_text(json.dumps({"folder": str(machine.root / "D" / "mon-hoc")}), encoding="utf-8")
    assert machine.current().name == "mon-hoc"  # another process changed it
    machine.clear()
    assert machine.chosen() is None
    with pytest.raises(machine.Unavailable, match="Chưa có thư mục"):
        machine.current()


def test_system_and_wide_folders_are_refused(machine):
    home, root = machine.home, machine.root
    for path in (root / "C" / "Windows", root / "C" / "Program Files", root / "C" / "Program Files (x86)", root / "C" / "ProgramData",
                 home / "AppData", home / "AppData" / "Local", root / "app", root / "app" / "data",   # closed, and inside
                 root / "C", root, home, root / "C" / "Users", root / "C" / "Users" / "Public",       # above them, profiles
                 home / ".ssh", home / ".ssh" / "keys"):
        assert machine.refusal(path), path
        with pytest.raises(ValueError):
            machine.choose(path)
    assert machine.chosen() is None


def test_a_drive_a_share_and_a_typed_name_are_refused(machine, monkeypatch):
    for drive in ("C:\\", os.path.splitdrive(machine.root)[0] + "\\"):
        assert "cả ổ đĩa" in machine.refusal(drive)
    assert machine.refusal("bai-tap") and machine.refusal("..") and machine.refusal("C:")
    assert machine.refusal(machine.root / "khong-co")
    monkeypatch.setattr(machine.os.path, "isdir", lambda path: True)
    assert "trên mạng" in machine.refusal(r"\\may-khac\chung\mon-hoc")


def test_a_junction_does_not_open_a_closed_folder(machine):
    import _winapi

    link = machine.root / "D" / "link"
    _winapi.CreateJunction(str(machine.root / "C" / "Windows"), str(link))
    assert machine.refusal(link)
    # the chosen folder itself is replaced by a junction afterwards
    chosen = machine.root / "D" / "mon-hoc"
    machine.choose(chosen)
    chosen.rmdir()
    with pytest.raises(machine.Unavailable, match="Không thấy"):
        machine.current()
    _winapi.CreateJunction(str(machine.home / "Documents"), str(chosen))
    with pytest.raises(machine.Unavailable, match="trỏ sang chỗ khác"):
        machine.current()


def test_a_folder_kept_by_hand_is_checked_too(machine):
    machine.SETTING.parent.mkdir()
    machine.SETTING.write_text(json.dumps({"folder": folder.real(machine.root / "C" / "Windows")}), encoding="utf-8")
    with pytest.raises(machine.Unavailable, match="của Windows"):
        machine.current()
    for broken in ("", "[]", '{"folder": 5}', '{"folder": ""}'):
        machine.SETTING.write_text(broken, encoding="utf-8")
        assert machine.chosen() is None


def test_the_real_list_covers_this_computer():
    fresh = importlib.util.module_from_spec(importlib.util.find_spec(folder.__name__))
    fresh.__spec__.loader.exec_module(fresh)
    for path in (os.environ["SystemRoot"], os.environ["SystemRoot"] + "\\System32", os.environ["ProgramFiles"], os.environ["LOCALAPPDATA"],
                 Path.home(), Path.home().parent, "C:\\", fresh.PROGRAM, fresh.PROGRAM / "docs"):
        assert fresh.refusal(path), path


def test_an_outside_agent_never_learns_the_folder():
    with owner_data.for_caller(trusted=False), pytest.raises(owner_data.Closed):
        folder.chosen()

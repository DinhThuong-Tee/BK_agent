"""The switch, and which places of the computer stay closed whatever it says (mcp_servers/services/computer_files/places.py)."""
from __future__ import annotations

import importlib
import os
import sys
from pathlib import Path

import pytest

from mcp_servers.core import owner_data
from mcp_servers.services.computer_files import places

pytestmark = pytest.mark.skipif(sys.platform != "win32", reason="Windows folders")


def _real_rules():
    fresh = importlib.util.module_from_spec(importlib.util.find_spec(places.__name__))
    fresh.__spec__.loader.exec_module(fresh)  # the rules tests/conftest.py switches off
    return fresh


@pytest.fixture
def machine(tmp_path, monkeypatch):
    """A Windows drive in miniature, with the real rules."""
    system = {name: tmp_path / "C" / name for name in ("Windows", "Program Files", "Program Files (x86)", "ProgramData")}
    home = tmp_path / "C" / "Users" / "an"
    for path in (*system.values(), home / "AppData" / "Local", home / "AppData" / "Roaming", home / "Documents" / "bai-tap", home / ".ssh" / "keys",
                 tmp_path / "C" / "Users" / "binh" / "AppData" / "x", tmp_path / "D" / "mon-hoc", tmp_path / "app" / "data"):
        path.mkdir(parents=True)
    for name, place in (("SystemRoot", "Windows"), ("ProgramFiles", "Program Files"), ("ProgramW6432", "Program Files"),
                        ("ProgramFiles(x86)", "Program Files (x86)"), ("ProgramData", "ProgramData")):
        monkeypatch.setenv(name, str(system[place]))
    monkeypatch.setenv("LOCALAPPDATA", str(home / "AppData" / "Local"))
    monkeypatch.setenv("APPDATA", str(home / "AppData" / "Roaming"))
    monkeypatch.setattr(Path, "home", classmethod(lambda cls: home))
    fresh = _real_rules()
    monkeypatch.setattr(fresh, "SETTING", tmp_path / "setting" / "computer-files.json")
    monkeypatch.setattr(fresh, "OLD_SETTING", tmp_path / "setting" / "work-folder.json")
    monkeypatch.setattr(fresh, "HOME", tmp_path / "app")
    monkeypatch.setattr(fresh, "PROGRAM", tmp_path / "app")
    fresh.root, fresh.home = Path(places.real(tmp_path)), Path(places.real(home))
    return fresh


def test_off_until_the_student_turns_it_on(machine):
    assert not machine.allowed()
    with pytest.raises(machine.Unavailable, match="Cài đặt → Tệp trên máy"):
        machine.check()
    machine.OLD_SETTING.parent.mkdir()
    machine.OLD_SETTING.write_text('{"folder": "D:\\\\x"}', encoding="utf-8")
    assert not machine.allowed()  # a folder chosen before is no word for the whole computer
    machine.switch(True)
    machine.check()
    assert machine.allowed() and not machine.OLD_SETTING.exists()
    for broken in ("", "[]", '{"on": "true"}', '{"on": 1}'):
        machine.SETTING.write_text(broken, encoding="utf-8")
        assert not machine.allowed()
    machine.switch(True)
    machine.switch(False)
    assert not machine.allowed()


def test_the_students_places_are_open_and_the_rest_closed(machine):
    home, root = machine.home, machine.root
    for path in (home, home / "Documents" / "bai-tap", home / "Desktop" / "chua-co.txt", root / "D", root / "D" / "mon-hoc"):
        assert machine.refusal(str(path)) is None, path
    for path in (root / "C" / "Windows" / "System32", root / "C" / "Program Files" / "x", root / "C" / "Program Files (x86)", root / "C" / "ProgramData",
                 home / "AppData" / "Local" / "Google", root / "C" / "Users" / "binh" / "AppData" / "x", root / "app" / "data" / "chat.sqlite3"):
        assert "không vào" in machine.refusal(str(path)), path
    for path in (home / ".ssh" / "keys", home / ".claude" / "x.json", home / ".aws", root / "D" / "code" / ".git" / "config"):
        assert "khóa và mật khẩu" in machine.refusal(str(path)), path
    assert machine.refusal(str(root / "D" / "WINDOWS-bai-tap")) is None  # only the start of the name is the same


def test_the_top_of_a_drive_and_letters_do_not_count(machine):
    for path in ("D:\\$RECYCLE.BIN\\x", "D:\\System Volume Information", "D:\\WINDOWS.OLD\\Users", "\\\\?\\D:\\Recovery"):
        assert machine.refusal(path), path
    assert machine.refusal(str(machine.home / "APPDATA" / "local").upper())
    assert machine.refusal("D:\\") is None and machine.refusal("D:\\Bài tập\\boot") is None


def test_a_folder_that_may_not_be_moved(machine, monkeypatch):
    monkeypatch.setattr(machine, "known", lambda: [machine.home / "Documents"])  # read from the registry of this computer
    for path in (machine.home, machine.home / "Documents", machine.home.parent, machine.root / "C", machine.root / "app", "C:\\"):
        assert machine.too_much(str(path)), path
    assert not machine.too_much(str(machine.home / "Documents" / "bai-tap")) and not machine.too_much(str(machine.root / "D"))


def test_the_real_rules_on_this_computer():
    fresh = _real_rules()
    for path in (os.environ["SystemRoot"] + "\\System32", os.environ["ProgramFiles"], os.environ["LOCALAPPDATA"], str(Path.home() / ".ssh" / "id"),
                 str(fresh.PROGRAM), str(fresh.PROGRAM / "docs"), str(fresh.HOME / "data")):
        assert fresh.refusal(path), path
    assert fresh.refusal(str(Path.home() / "Documents" / "bai-tap.docx")) is None
    assert os.environ["SystemDrive"][0].upper() in fresh.drives() and all(path.is_dir() for path in fresh.starts())


def test_an_outside_agent_never_learns_whether_it_is_on():
    with owner_data.for_caller(trusted=False), pytest.raises(owner_data.Closed):
        places.allowed()

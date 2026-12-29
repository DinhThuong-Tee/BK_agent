"""The installer (scripts/release/bk-agent.iss) and the app agree on the names they share; installer.py packs what it is given."""
from __future__ import annotations

import json
import re
import subprocess
from pathlib import Path

import pytest

from app.core import paths
from app.core.updates import setup_program
from desktop import autostart, shell, single_instance, webview2
from scripts.release import build, common, installer, scan

SCRIPT = installer.SCRIPT.read_text(encoding="utf-8")


def constant(name: str) -> str:
    """The text of a constant of [Code], put together from the parts between «+»."""
    return "".join(re.findall(r"'([^']*)'", re.search(rf"^  {name} = (.*?);", SCRIPT, re.M | re.S)[1]))


def test_a_new_version_replaces_everything_an_installation_puts_in_the_folder():
    parts = constant("Parts").split()
    assert scan.TOP <= set(parts), "bk-agent.iss: thêm tên mới vào Parts, không bỏ tên cũ"
    assert parts[-1] == "release.json"  # Settle counts on it


def test_the_installer_knows_the_running_app(monkeypatch):
    monkeypatch.setattr(paths, "PACKAGED", True)
    monkeypatch.delenv(paths.HOME_VARIABLE, raising=False)
    assert f"'Local\\BK-Agent.Desktop{single_instance.mark()}'" in SCRIPT  # with a folder of its own: try_installer.py
    assert re.findall(r'AppUserModelID: "(.*?)"', SCRIPT) == [shell.APP_ID] * 2
    assert shell.parse_args(["--quit"]).quit and 'bk_agent.py" --quit' in SCRIPT


def test_the_uninstaller_knows_what_the_app_left_on_the_computer(tmp_path):
    assert constant("RunKey") == autostart.RUN_KEY and SCRIPT.count(f"RunKey, '{autostart.VALUE_NAME}'") == 2
    (tmp_path / paths.RELEASE).write_text("{}", encoding="utf-8")
    home = paths.find_home(tmp_path, {"LOCALAPPDATA": "local"}).relative_to(Path("local"))
    assert f"ExpandConstant('{{localappdata}}\\{home}')" in SCRIPT and SCRIPT.count("{localappdata}") == 1  # DataFolder
    assert f"GetEnv('{paths.HOME_VARIABLE}')" in SCRIPT


def test_the_installer_leaves_itself_where_the_app_looks_for_the_version_before():
    kept = setup_program.file_of("{#Version}")
    assert f"Kept := Updates + '\\{kept.name}'" in SCRIPT
    assert f"AddBackslash(DataFolder) + '{kept.parent.relative_to(paths.HOME)}'" in SCRIPT
    assert f"Result := {setup_program.NOT_SWAPPED};" in SCRIPT


def test_the_installer_looks_for_webview2_where_the_app_does():
    assert constant("WebView2") == "\\" + webview2.CLIENT
    assert '"{app}\\' + "\\".join(webview2.INSTALLER.relative_to(paths.PROGRAM).parts) + '"' in SCRIPT


def test_windows_takes_every_version_for_the_same_app():
    trial, real = re.findall(r'#define Id "\{(\{[0-9A-F-]{36}\})"', SCRIPT)
    assert real == "{8395FD11-51C9-4CC4-B611-35B22C078740}" != trial  # never change it: the next version would be a second app
    assert re.fullmatch(r"\d+(\.\d+){1,3}", json.loads(build.VERSIONS.read_text(encoding="utf-8"))["app"])  # VersionInfoVersion takes no other


@pytest.fixture
def compile_with(monkeypatch, tmp_path):
    """pack() with a stand-in for the compiler; gives its command line."""
    monkeypatch.setattr(installer, "BUILD", tmp_path)
    monkeypatch.setattr(installer, "compiler", lambda: "ISCC.exe")
    monkeypatch.setattr(installer, "fetch", lambda url, digest, folder: folder / url.rsplit("/", 1)[1])
    program = tmp_path / "BK-Agent"
    (program / "app").mkdir(parents=True)
    (program / "app" / "main.py").write_text("x = 1\n", encoding="utf-8")
    (program / "release.json").write_text('{"app": "1.2.3", "corpus": "2026.12.29"}', encoding="utf-8")

    def run(code: int, says: str = "") -> list[str]:
        seen = []

        def compiler(command, **_):
            seen.extend(command)
            name = next(word[2:] for word in command if word.startswith("/F"))
            if not code:
                (tmp_path / f"{name}.exe").write_bytes(b"MZ")
            return subprocess.CompletedProcess(command, code, says, "")
        monkeypatch.setattr(installer.subprocess, "run", compiler)
        installer.pack(program)
        return seen
    return run


def test_pack_names_the_installer_after_its_version_and_writes_its_hash(compile_with, tmp_path):
    command = compile_with(0)
    assert {"/DVersion=1.2.3", "/DLongest=21", f"/DSource={tmp_path / 'BK-Agent'}", "/FBK-Agent-Setup-1.2.3"} <= set(command)  # app\\is-….tmp
    assert all((tmp_path / "pictures" / f"{name}.png").is_file() and f"{{#Pictures}}\\{name}.png" in SCRIPT for name in ("side", "corner"))
    digest = common.sha256(tmp_path / "BK-Agent-Setup-1.2.3.exe")
    assert (tmp_path / "BK-Agent-Setup-1.2.3.exe.sha256").read_bytes() == f"{digest}  BK-Agent-Setup-1.2.3.exe\n".encode()


def test_pack_says_what_the_compiler_said(compile_with):
    with pytest.raises(common.Stop, match="Unknown preprocessor directive"):
        compile_with(2, "Error on line 233: Unknown preprocessor directive.")

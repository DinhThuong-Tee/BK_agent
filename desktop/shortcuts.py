r"""Desktop and Start Menu shortcuts that start BK-Agent with the pythonw.exe beside the Python running this (no
console window).

    .\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts            # create or update both
    .\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts --remove   # delete both

The .lnk files are written by Windows' own WScript.Shell through PowerShell, so no extra Python package is needed.
"""
from __future__ import annotations

import argparse
import os
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from app.core.paths import PROGRAM
from desktop.autostart import pythonw

NAME = "BK-Agent"
ICON = Path(__file__).resolve().parent / "assets" / "bk-agent.ico"


@dataclass(frozen=True)
class Shortcut:
    path: Path
    target: Path
    arguments: str
    working_dir: Path
    icon: Path
    description: str = "BK-Agent: trợ lý cá nhân cho sinh viên HUST"


def shell_folder(csidl: int) -> Path | None:
    """A Windows shell folder, following redirection (a Desktop moved into OneDrive, for example)."""
    if sys.platform != "win32":
        return None
    import ctypes

    buffer = ctypes.create_unicode_buffer(260)
    if ctypes.windll.shell32.SHGetFolderPathW(None, csidl, None, 0, buffer) != 0:
        return None
    return Path(buffer.value)


CSIDL_PROGRAMS, CSIDL_DESKTOPDIRECTORY = 0x02, 0x10


def locations(desktop: Path | None = None, programs: Path | None = None) -> list[Path]:
    """Where the shortcuts go: the user's Desktop and Start Menu (no admin rights needed)."""
    desktop = desktop or shell_folder(CSIDL_DESKTOPDIRECTORY) or Path.home() / "Desktop"
    programs = programs or shell_folder(CSIDL_PROGRAMS) or Path(
        os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming")) / "Microsoft" / "Windows" / "Start Menu" / "Programs"
    return [desktop / f"{NAME}.lnk", programs / f"{NAME}.lnk"]


def plan(root: Path = PROGRAM, places: list[Path] | None = None) -> list[Shortcut]:
    arguments = f'-X utf8 "{root / "bk_agent.py"}"'
    return [Shortcut(path, pythonw(), arguments, root, ICON) for path in (places or locations())]


def _ps_quote(value: object) -> str:
    return "'" + str(value).replace("'", "''") + "'"


def powershell_script(item: Shortcut) -> str:
    """The PowerShell that writes one .lnk (every value single-quoted, so paths with spaces or $ stay literal)."""
    return "; ".join((
        "$ErrorActionPreference = 'Stop'",
        "$shell = New-Object -ComObject WScript.Shell",
        f"$link = $shell.CreateShortcut({_ps_quote(item.path)})",
        f"$link.TargetPath = {_ps_quote(item.target)}",
        f"$link.Arguments = {_ps_quote(item.arguments)}",
        f"$link.WorkingDirectory = {_ps_quote(item.working_dir)}",
        f"$link.IconLocation = {_ps_quote(str(item.icon) + ',0')}",
        f"$link.Description = {_ps_quote(item.description)}",
        "$link.Save()",
    ))


def create(items: list[Shortcut]) -> None:
    if not items[0].target.is_file():
        raise SystemExit(f"Không thấy {items[0].target}. Tạo .venv trước (xem CLAUDE.md).")
    for item in items:
        item.path.parent.mkdir(parents=True, exist_ok=True)
        subprocess.run(["powershell.exe", "-NoProfile", "-NonInteractive", "-Command", powershell_script(item)],
                       check=True)
        print(f"Đã tạo {item.path}")


def remove(items: list[Shortcut]) -> None:
    for item in items:
        if item.path.is_file():
            item.path.unlink()
            print(f"Đã xóa {item.path}")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--remove", action="store_true", help="xóa các lối tắt")
    args = parser.parse_args(argv)
    items = plan()
    remove(items) if args.remove else create(items)
    return 0


if __name__ == "__main__":
    sys.exit(main())

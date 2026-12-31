"""Try bk-agent.iss on this computer: every way an installation can end, on a program of a few small files. About a minute;
run it after any change of that file and before a release (docs/release.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/release/try_installer.py

Not in the test suite: it needs Inno Setup and, while it runs, writes in this account's registry and Start menu. To Windows
it installs another app, «BK-Agent thử», so the real one is left alone; at the end nothing of it is left.
"""
from __future__ import annotations

import ctypes
import json
import os
import shutil
import subprocess
import sys
import time
import winreg
from pathlib import Path

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))
# The installers started here inherit it, so nothing touches the data of the real app; the app's modules read it when imported.
DATA = REPO / ".release" / "try" / "Dữ Liệu ĐÃ CÀI"
os.environ["BK_AGENT_HOME"] = str(DATA)

from app.core.updates import setup_program  # noqa: E402
from desktop.single_instance import MUTEX_NAME  # noqa: E402
from scripts.release import installer, scan  # noqa: E402
from scripts.release.common import ROOT, Stop, say  # noqa: E402

PLACE = DATA.parent
TARGET = PLACE / "Người dùng thử" / "BK-Agent thử"
UNINSTALL = r"Software\Microsoft\Windows\CurrentVersion\Uninstall\{219E0610-9131-4599-9958-5E7DE7159F3F}_is1"
SHORTCUT = Path(os.environ.get("APPDATA", "")) / "Microsoft" / "Windows" / "Start Menu" / "Programs" / "BK-Agent thử.lnk"
SILENT = ("/VERYSILENT", "/SUPPRESSMSGBOXES", "/NORESTART")
OLD, NEW = "0.1.0", "0.2.0"
NOT_SWAPPED = setup_program.NOT_SWAPPED
FOLDERS = sorted(scan.TOP - {"release.json", "bk_agent.py", "run_local.py"})
PARTS = [*FOLDERS, "bk_agent.py", "run_local.py"]  # release.json moves last
versions = {version: PLACE / version for version in (OLD, NEW)}
results: list[bool] = []


def step(name: str, ok: object, note: object = "") -> None:
    results.append(bool(ok))
    say(f"  {'đạt ' if ok else 'HỎNG'}  {name}" + (f": {note}" if note != "" else ""))


def write_version(version: str) -> None:
    root = versions[version]
    for name in FOLDERS:
        (root / name / version).mkdir(parents=True)
        (root / name / version / "tep.txt").write_text(name, encoding="utf-8")
        (root / name / "chung.txt").write_text(version, encoding="utf-8")
    (root / "desktop" / "assets").mkdir()
    shutil.copy(ROOT / "desktop" / "assets" / "bk-agent.ico", root / "desktop" / "assets")
    shutil.copy(Path(os.environ["SYSTEMROOT"]) / "System32" / "where.exe", root / "python" / "pythonw.exe")  # starts and ends at once
    (root / "bk_agent.py").write_text(version, encoding="utf-8")
    if version == OLD:  # the new one no longer has this part
        (root / "run_local.py").write_text(version, encoding="utf-8")
    (root / "release.json").write_text(json.dumps({"app": version, "corpus": "2026.12.29"}), encoding="utf-8")


def files(folder: Path) -> dict[str, bytes]:
    return {path.relative_to(folder).as_posix(): path.read_bytes() for path in folder.rglob("*")
            if path.is_file() and not path.name.startswith("unins000.")}


def holds() -> str:
    """The version in the folder when it is there whole and alone."""
    if not TARGET.is_dir():
        return "không có"
    have = files(TARGET)
    left = [name for name in (".new", ".old", ".trash") if (TARGET / name).exists()]
    return next((version for version, root in versions.items() if have == files(root) and not left), f"lẫn lộn, {len(have)} tệp {left}")


def run(setup: Path, *switches: str, folder: Path = TARGET) -> int:
    return subprocess.run([str(setup), *SILENT, "/MERGETASKS=!desktopicon", f"/DIR={folder}", *switches], timeout=120).returncode


def uninstall(folder: Path) -> int:
    code = subprocess.run([str(folder / "unins000.exe"), *SILENT], timeout=120).returncode
    for _ in range(40):  # it goes on in a copy of itself
        if not folder.exists():
            break
        time.sleep(0.25)
    return code


def put(version: str) -> None:
    shutil.rmtree(TARGET, ignore_errors=True)
    shutil.copytree(versions[version], TARGET)


def move(names: list[str], source: Path, target: Path) -> None:
    target.mkdir(exist_ok=True)
    for name in names:
        if (source / name).exists():
            (source / name).rename(target / name)


def in_windows(name: str) -> str | None:
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, UNINSTALL) as key:
            return winreg.QueryValueEx(key, name)[0]
    except OSError:
        return None


def kept() -> list[str]:
    """The installers in the data folder."""
    folder = setup_program.FOLDER
    return sorted(path.name for path in folder.iterdir()) if folder.is_dir() else []


def keeps_itself(old: Path, new: Path) -> None:
    """For the app to go back to the version before (app/core/updates/opening.py). The folder holds NEW, installed after OLD."""
    files_of = {version: setup_program.file_of(version) for version in versions}
    same = all(files_of[version].is_file() and files_of[version].read_bytes() == setup.read_bytes() for version, setup in ((OLD, old), (NEW, new)))
    step("mỗi bản để lại bộ cài của mình", same and len(kept()) == 2, kept())
    code = run(files_of[OLD], "/OPEN=1")
    step("quay lại bản cũ bằng bộ cài đã giữ", code == 0 and holds() == OLD and files_of[OLD].read_bytes() == old.read_bytes() and len(kept()) == 2,
         f"mã {code}, {holds()}, {kept()}")
    shutil.rmtree(setup_program.FOLDER)
    setup_program.FOLDER.write_text("không phải thư mục", encoding="utf-8")
    code = run(new)
    step("không giữ được bộ cài: vẫn cài xong", code == 0 and holds() == NEW, f"mã {code}, {holds()}")
    setup_program.FOLDER.unlink()


def opened_with(setup: Path, *switches: str) -> list[str]:
    """How the installer opened the app at its end: from its own log, since the program here ends at once."""
    log = PLACE / "mo-app.log"
    run(setup, *switches, f"/LOG={log}")
    lines = log.read_text(encoding="utf-8-sig").splitlines()
    log.unlink()
    return [line.rsplit("bk_agent.py", 1)[1].strip('" ') for line in lines if "Parameters:" in line and "bk_agent.py" in line and "--quit" not in line]


def opens_again(new: Path) -> None:
    for switches, expected in (((), []), (("/OPEN=1",), [""]), (("/OPEN=tray",), ["--tray"])):
        found = opened_with(new, *switches)
        step(f"{' '.join(switches) or 'không có /OPEN'}: {'không mở app' if not expected else 'mở app ở khay' if expected[0] else 'mở cửa sổ app'}",
             found == expected and holds() == NEW, found)


def installs_and_updates(old: Path, new: Path) -> None:
    code = run(old)
    step("cài mới", code == 0 and holds() == OLD and SHORTCUT.exists() and in_windows("DisplayVersion") == OLD, f"mã {code}, {holds()}")
    (TARGET / "ghi-chu.txt").write_text("của người dùng", encoding="utf-8")
    code = run(new)
    note = (TARGET / "ghi-chu.txt").is_file()
    (TARGET / "ghi-chu.txt").unlink(missing_ok=True)
    step("lên bản mới, tệp của người dùng còn nguyên", code == 0 and note and holds() == NEW and in_windows("DisplayVersion") == NEW, f"mã {code}, {holds()}")


def failures(old: Path, new: Path, broken: Path) -> None:
    """Each leaves the folder as a power cut would, then the next installation fails too: one whole version must be left."""
    put(OLD)
    step("hỏng khi đang chép", run(broken) not in (0, NOT_SWAPPED) and holds() == OLD, holds())
    put(OLD)
    shutil.copytree(versions[NEW] / "app", TARGET / ".new" / "app")
    step("ngắt khi đang chép", run(broken) and holds() == OLD, holds())
    for count in (1, 5, len(PARTS)):
        put(OLD)
        move(PARTS[:count], TARGET, TARGET / ".old")
        step(f"ngắt khi đã dời {count}/{len(PARTS)} phần cũ", run(broken) and holds() == OLD, holds())
    for count in (0, 1, 6, len(PARTS)):
        put(OLD)
        shutil.copytree(versions[NEW], TARGET / ".new")
        move([*PARTS, "release.json"], TARGET, TARGET / ".old")
        move(PARTS[:count], TARGET / ".new", TARGET)
        step(f"ngắt khi đã đặt {count}/{len(PARTS)} phần mới", run(broken) and holds() == OLD, holds())
    put(NEW)
    shutil.copytree(versions[OLD], TARGET / ".old")
    step("ngắt khi vừa đổi xong", run(broken) and holds() == NEW, holds())
    put(NEW)
    shutil.copytree(versions[OLD] / "skills", TARGET / ".trash" / "skills")
    step("ngắt khi đang dọn bản cũ", run(broken) and holds() == NEW, holds())

    shutil.rmtree(TARGET)
    shutil.copytree(versions[OLD], TARGET / ".new")
    move(PARTS[:4], TARGET / ".new", TARGET)
    (TARGET / ".old").mkdir()
    step("lần cài đầu bị ngắt khi đang đặt", run(broken) and holds() == "không có", holds())
    shutil.copytree(versions[OLD] / "app", TARGET / ".new" / "app")
    step("lần cài đầu bị ngắt khi đang chép, cài lại được", run(old) == 0 and holds() == OLD, holds())


def busy(new: Path) -> None:
    """The folder holds OLD and something is in the way."""
    with (TARGET / "skills" / "chung.txt").open("rb"):  # Python lets nobody rename the folder of an open file
        code = run(new)
    step("chương trình khác đang mở tệp: giữ bản cũ", code == NOT_SWAPPED and holds() == OLD, f"mã {code}, {holds()}")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.CreateMutexW.restype = ctypes.c_void_p
    mutex = kernel32.CreateMutexW(None, False, MUTEX_NAME)  # as if the app were open
    code = run(new, "/IFCLOSED=1")
    step("/IFCLOSED=1 khi app đang mở: giữ bản cũ", code == NOT_SWAPPED and holds() == OLD, f"mã {code}, {holds()}")
    code = run(new)
    step("app không chịu tắt: giữ bản cũ", code == NOT_SWAPPED and holds() == OLD, f"mã {code}, {holds()}")
    step("chưa đổi được thì không giữ bộ cài mới", setup_program.file_of(NEW).name not in kept(), kept())
    kernel32.CloseHandle(ctypes.c_void_p(mutex))
    code = run(new, "/IFCLOSED=1")
    step("/IFCLOSED=1 khi app đã tắt: lên bản mới", code == 0 and holds() == NEW, f"mã {code}, {holds()}")


def places(old: Path) -> None:
    other = PLACE / "Tài liệu của tôi"
    other.mkdir()
    (other / "luận văn.docx").write_text("của người dùng", encoding="utf-8")
    code = run(old, folder=other)
    step("từ chối thư mục đang có tệp khác", code and [path.name for path in other.iterdir()] == ["luận văn.docx"], f"mã {code}")
    longest = 260 - len("\\.new\\") - installer.room(versions[OLD])  # one character too many
    for length, fits in ((longest, False), (longest - 1, True)):
        folder = PLACE / ("x" * 90) / ("y" * (length - len(str(PLACE)) - 92))
        code = run(old, folder=folder)
        step(f"đường dẫn {len(str(folder))} ký tự: {'cài được' if fits else 'từ chối'}", (code == 0) == fits == folder.exists(), f"mã {code}")
    before = kept()
    uninstall(folder)
    step("gỡ khi chưa có dữ liệu nào: thư mục dữ liệu cũng hết", before and not DATA.exists(), before)


def main() -> None:
    if os.name != "nt":
        raise Stop("chỉ thử được trên Windows")
    if in_windows("DisplayName"):
        raise Stop("máy này đang có «BK-Agent thử»; gỡ nó trong Settings → Apps rồi chạy lại")
    shutil.rmtree(PLACE, ignore_errors=True)
    for version in versions:
        write_version(version)
    old, new = (installer.pack(versions[version], f"try-{version}", Trial="1") for version in versions)
    broken = installer.pack(versions[NEW], "try-hong", Trial="1", Broken="1")

    installs_and_updates(old, new)
    opens_again(new)
    keeps_itself(old, new)
    failures(old, new, broken)
    busy(new)
    (DATA / "data").mkdir()
    (DATA / "data" / "lich.txt").write_text("của người dùng", encoding="utf-8")
    code = uninstall(TARGET)
    step("gỡ sạch", code == 0 and holds() == "không có" and not SHORTCUT.exists() and in_windows("DisplayName") is None, f"mã {code}, {holds()}")
    step("gỡ: dữ liệu ở lại, bộ cài đã giữ thì không", list(files(DATA)) == ["data/lich.txt"] and not setup_program.FOLDER.exists(), sorted(files(DATA)))
    shutil.rmtree(DATA)
    places(old)

    for path in installer.BUILD.glob("try-*"):
        path.unlink()
    shutil.rmtree(PLACE, ignore_errors=True)
    say(f"{sum(results)}/{len(results)} bước đạt")
    if not all(results):
        raise Stop("bộ cài chưa phát hành được")


if __name__ == "__main__":
    main()

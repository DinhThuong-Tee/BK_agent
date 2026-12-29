"""Pack the folder build.py made into the one file a student downloads: BK-Agent-Setup-<version>.exe (bk-agent.iss; how to
release: docs/release.md). build.py calls it; alone it packs the folder again:

    .venv\\Scripts\\python.exe -X utf8 scripts/release/installer.py

Inno Setup is unpacked in .release/cache in its portable mode: nothing is installed on this computer. The .sha256 beside the
result is what the download page shows.
"""
from __future__ import annotations

import json
import subprocess
import sys
import time
from pathlib import Path

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))

from desktop.make_icon import draw  # noqa: E402
from scripts.release.common import CACHE, ROOT, WORK, Stop, fetch, say, sha256  # noqa: E402

SCRIPT = ROOT / "scripts" / "release" / "bk-agent.iss"
BUILD = WORK / "build"
INNO = "6.7.4"
INNO_SETUP = (f"https://github.com/jrsoftware/issrc/releases/download/is-6_7_4/innosetup-{INNO}.exe",
              "a549929319f9120716677c685535ca4671e4b937b5fdc87e2585f32d8eb30e8c")
TEXTS = ("https://raw.githubusercontent.com/jrsoftware/issrc/is-6_7_4/Files/Languages/Unofficial/Vietnamese.isl",
         "826bc509b612d96ccfec89b81956640a3b56b547d194404e5ff95ae1a85babf0")


def compiler() -> Path:
    folder = CACHE / "innosetup"
    program = folder / INNO / "ISCC.exe"
    if not program.is_file():
        subprocess.run([str(fetch(*INNO_SETUP, folder=folder)), "/PORTABLE=1", "/CURRENTUSER", "/VERYSILENT", "/SUPPRESSMSGBOXES",
                        "/NORESTART", f"/DIR={program.parent}"], check=True)
    if not program.is_file():
        raise Stop(f"không giải nén được Inno Setup vào {program.parent}")
    return program


def room(program: Path) -> int:
    """How many of the 260 characters of a Windows path the files of ``program`` need: a folder's own path must leave 12 of
    them free, and Setup first writes a file as «is-», ten letters and «.tmp» beside its place."""
    paths = [(path.relative_to(program), path.is_dir()) for path in program.rglob("*")]
    return max(len(str(path)) + 12 if folder else len(str(path.with_name("is-0123456789.tmp" if len(path.name) < 17 else path.name)))
               for path, folder in paths)


def pictures(folder: Path) -> Path:
    """The app's logo for the windows of Setup, in place of Inno Setup's box: in the corner, and beside the last page. The
    sizes are what a screen at 250% needs."""
    folder.mkdir(parents=True, exist_ok=True)
    for name, size, logo, panel in (("corner", (159, 159), 111, (255, 255, 255, 0)), ("side", (534, 1022), 250, (232, 238, 252, 255))):
        image = Image.new("RGBA", size, panel)
        image.alpha_composite(draw(logo), ((size[0] - logo) // 2, (size[1] - logo) // 2))
        image.save(folder / f"{name}.png")
    return folder


def pack(program: Path, name: str = "", **defines: str) -> Path:
    """The installer of ``program``, a folder that scan.py has passed; ``defines`` go to bk-agent.iss."""
    started = time.monotonic()
    version = json.loads((program / "release.json").read_text(encoding="utf-8"))["app"]
    name = name or f"BK-Agent-Setup-{version}"
    values = {"Source": str(program), "Longest": str(room(program)), "Version": version,
              "Texts": str(fetch(*TEXTS, folder=CACHE / "innosetup")), "Pictures": str(pictures(BUILD / "pictures")), **defines}
    done = subprocess.run([str(compiler()), "/Q", f"/O{BUILD}", f"/F{name}", *(f"/D{key}={value}" for key, value in values.items()), str(SCRIPT)],
                          capture_output=True, text=True, encoding="utf-8", errors="replace")
    if done.returncode:
        raise Stop("Inno Setup không đóng gói được:\n" + (done.stdout + done.stderr)[-2000:])
    result = BUILD / f"{name}.exe"
    digest = sha256(result)
    result.with_name(result.name + ".sha256").write_text(f"{digest}  {result.name}\n", encoding="ascii", newline="\n")
    say(f"Bộ cài: {result}, {result.stat().st_size / 1e6:.0f} MB, {time.monotonic() - started:.0f} s\n  SHA-256 {digest}")
    return result


if __name__ == "__main__":
    pack(BUILD / "BK-Agent")

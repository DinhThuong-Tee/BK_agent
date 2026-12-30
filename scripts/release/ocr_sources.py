"""The source code that goes up beside the reading tool (scripts/release/ocr_tool.py): the tool is passed on under the
GPL (it carries JBIG-KIT), so whoever can download it must be able to get the source of the same versions from the same
place. ``ocr_sources.json`` pins each archive.

    .venv\\Scripts\\python.exe -X utf8 -m scripts.release.ocr_sources

Downloads what ``.release/cache/ocr-sources`` does not hold yet (about 130 MB), checks each SHA-256 and writes
``.release/publish/cong-cu/<name>-source.zip``. No paid call, nothing uploaded.
"""
from __future__ import annotations

import json
import shutil
import zipfile
from pathlib import Path

from scripts.release import ocr_tool
from scripts.release.common import fetch

MANIFEST = Path(__file__).with_name("ocr_sources.json")
CACHE = ocr_tool.ROOT / ".release" / "cache" / "ocr-sources"  # its own folder: nothing here goes into the installer
TARGET = ocr_tool.TARGET.with_name(ocr_tool.TARGET.stem + "-source.zip")


def build(target: Path = TARGET) -> int:
    entries = json.loads(MANIFEST.read_text(encoding="utf-8"))
    files = [fetch(entry["url"], entry["sha256"], CACHE) for entry in entries]
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as package:  # stored: every file is already compressed
        for entry, path in zip(entries, files):
            with package.open(zipfile.ZipInfo(entry["name"], ocr_tool.STAMP), "w") as out, path.open("rb") as stream:
                shutil.copyfileobj(stream, out)
    return target.stat().st_size


if __name__ == "__main__":
    size = build()
    print(f"{TARGET}\nsize: {size}")

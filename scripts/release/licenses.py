"""The licences of everything a release carries besides BK-Agent itself, in its folder ``licenses/``.

A Python package keeps its licence in ``python/Lib/site-packages/<package>.dist-info/``; the few without one get theirs from
``MISSING``. The rest (Python, the script sandbox and its libraries, the web pages' libraries, Microsoft's DLLs) is copied
here. ``THIRD-PARTY.txt`` lists it all.
"""
from __future__ import annotations

import importlib.metadata
import json
import re
import shutil
from pathlib import Path

from scripts.release.common import ROOT, Stop

TEXTS = ROOT / "scripts" / "release" / "licenses"
# Packages that carry no licence text: the one their metadata names.
MISSING = {"flatbuffers": "Apache-2.0.txt", "tokenizers": "Apache-2.0.txt", "proxy_tools": "proxy_tools.txt"}
LICENCE_FILE = re.compile(r"licen[cs]e|copying|notice", re.IGNORECASE)
HEAD = """Phần mềm và dữ liệu của bên thứ ba đi kèm BK-Agent
==================================================

BK-Agent dùng các phần dưới đây, mỗi phần theo giấy phép riêng của nó. Gói Python nào có tệp giấy phép thì tệp đó nằm trong
python\\Lib\\site-packages\\<tên gói>.dist-info\\; các tệp còn lại nằm cạnh tệp này.

Gói theo LGPL và MPL (pystray, certifi, tqdm) đi kèm nguyên mã nguồn, không sửa: bạn thay được chúng ngay trong
python\\Lib\\site-packages\\.

BK-Agent không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội. Văn bản quy chế trong corpus\\ thuộc các đơn vị ban
hành và các trang đã đăng; mỗi tệp ghi rõ nguồn.

"""


def _named(dist: importlib.metadata.Distribution) -> str:
    meta = dist.metadata
    given = meta.get("License-Expression") or (meta.get("License") or "").strip().split("\n")[0][:60]
    found = [entry.split("::")[-1].strip() for entry in meta.get_all("Classifier") or [] if entry.startswith("License ::")]
    return given or "; ".join(found) or "xem tệp giấy phép"


def python_packages(site: Path, out: Path) -> list[str]:
    lines = []
    for dist in sorted(importlib.metadata.distributions(path=[str(site)]), key=lambda item: item.metadata["Name"].lower()):
        name = dist.metadata["Name"]
        folder = Path(str(dist._path))  # noqa: SLF001 - the dist-info folder has no public name
        own = [path for path in folder.rglob("*") if path.is_file() and (LICENCE_FILE.search(path.name) or "licenses" in path.parts)]
        package = [path for path in (site / name.replace("-", "_")).glob("*") if path.is_file() and LICENCE_FILE.search(path.name)]
        if not own and not package:
            text = MISSING.get(name.replace("-", "_"))
            if text is None:
                raise Stop(f"gói {name} không kèm giấy phép; thêm vào scripts/release/licenses.py (MISSING)")
            shutil.copyfile(TEXTS / text, out / f"{name}.txt")
        lines.append(f"- {name} {dist.version}: {_named(dist)}")
    return lines


def web_packages(out: Path) -> list[str]:
    """The libraries compiled into the pages: those of web/package-lock.json that are not only for development."""
    lines = []
    lock = json.loads((ROOT / "web" / "package-lock.json").read_text(encoding="utf-8"))
    for place, entry in lock["packages"].items():
        if not place or entry.get("dev") or entry.get("devOptional") or entry.get("peer"):
            continue
        name = place.split("node_modules/")[-1]
        texts = [path for path in (ROOT / "web" / place).glob("*") if path.is_file() and LICENCE_FILE.search(path.name)]
        if not texts:
            raise Stop(f"không thấy giấy phép của {name} trong web/{place}")
        shutil.copyfile(texts[0], out / f"web-{name.strip('@').replace('/', '-')}.txt")
        lines.append(f"- {name} {entry['version']}: {entry.get('license', '')}")
    return lines


def write(program: Path, extra: list[str]) -> None:
    """``extra``: lines for what build.py put in itself (Python, the sandbox, the DLLs), whose texts it copied to licenses/."""
    out = program / "licenses"
    out.mkdir(parents=True, exist_ok=True)
    parts = [("Thư viện Python", python_packages(program / "python" / "Lib" / "site-packages", out)),
             ("Thư viện của giao diện web", web_packages(out)), ("Phần khác", extra)]
    text = HEAD + "\n".join(f"{title}\n{'-' * len(title)}\n" + "\n".join(lines) + "\n" for title, lines in parts)
    (out / "THIRD-PARTY.txt").write_text(text, encoding="utf-8", newline="\n")

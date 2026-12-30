"""The reading tool the app downloads on «Tải công cụ đọc ảnh» (app/skill_runtime/document_reader/ocr_tool.py): Tesseract
with Vietnamese, cut down to what ``tesseract.exe`` needs, from the copy in ``.tools/Tesseract``.

    .venv\\Scripts\\python.exe -X utf8 -m scripts.release.ocr_tool

Writes ``.release/publish/cong-cu/<name>.zip`` for the owner to upload to the release tagged ``cong-cu``, and prints the
size and SHA-256 to pin in the app. The same input gives the same bytes. No paid call, nothing uploaded.
"""
from __future__ import annotations

import hashlib
import struct
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
SOURCE = ROOT / ".tools" / "Tesseract"
NAME = "tesseract-5.5.3-vie.zip"
TARGET = ROOT / ".release" / "publish" / "cong-cu" / NAME
LANGUAGES = ("vie", "eng")
STAMP = (2026, 12, 30, 0, 0, 0)
NOTICE = """Công cụ đọc ảnh của BK-Agent: Tesseract OCR và các thư viện đi cùng, không sửa đổi.

Tesseract OCR: Apache License 2.0 (xem LICENSE), https://github.com/tesseract-ocr/tesseract
Dữ liệu ngôn ngữ vie, eng: Apache License 2.0, https://github.com/tesseract-ocr/tessdata_fast
Bản dựng cho Windows: UB Mannheim, https://github.com/UB-Mannheim/tesseract/wiki

Mỗi thư viện .dll giữ giấy phép của dự án làm ra nó; mã nguồn và giấy phép có ở https://packages.msys2.org :
{libraries}
"""


def imports(path: Path) -> list[str]:
    """The DLLs a Windows program names in its import tables."""
    data = path.read_bytes()
    pe = struct.unpack_from("<I", data, 0x3C)[0]
    count, optional = struct.unpack_from("<H", data, pe + 6)[0], struct.unpack_from("<H", data, pe + 20)[0]
    start = pe + 24
    directories = start + (112 if struct.unpack_from("<H", data, start)[0] == 0x20B else 96)
    sections = [struct.unpack_from("<8sIIII", data, start + optional + 40 * number) for number in range(count)]

    def offset(address: int) -> int:
        for _, size, virtual, raw_size, raw in sections:
            if virtual <= address < virtual + max(size, raw_size):
                return raw + address - virtual
        raise ValueError(f"{path.name}: không đọc được bảng import")

    found = []
    for index, step, name_at in ((1, 20, 12), (13, 32, 4)):  # the import and the delay-import table
        address = struct.unpack_from("<I", data, directories + 8 * index)[0]
        at = offset(address) if address else 0
        while at and (name := struct.unpack_from("<I", data, at + name_at)[0]):
            text = offset(name)
            found.append(data[text:data.index(b"\0", text)].decode())
            at += step
    return found


def needed(folder: Path) -> list[Path]:
    """``tesseract.exe``, every DLL of the folder it needs, the language data and the licence."""
    have = {path.name.lower(): path for path in folder.glob("*.dll")}
    libraries: dict[str, Path] = {}
    pending = [folder / "tesseract.exe"]
    while pending:
        for name in imports(pending.pop()):
            path = have.get(name.lower())  # any other is a part of Windows
            if path and path.name not in libraries:
                libraries[path.name] = path
                pending.append(path)
    return [folder / "tesseract.exe", *(libraries[name] for name in sorted(libraries)),
            *(folder / "tessdata" / f"{language}.traineddata" for language in LANGUAGES), folder / "doc" / "LICENSE"]


def build(source: Path = SOURCE, target: Path = TARGET) -> tuple[int, str]:
    files = needed(source)
    libraries = "\n".join(path.name for path in files if path.suffix == ".dll")
    entries = [(("LICENSE" if path.name == "LICENSE" else path.relative_to(source).as_posix()), path.read_bytes()) for path in files]
    entries.append(("THIRD-PARTY.txt", NOTICE.format(libraries=libraries).encode("utf-8")))
    target.parent.mkdir(parents=True, exist_ok=True)
    with zipfile.ZipFile(target, "w") as package:
        for name, data in entries:
            info = zipfile.ZipInfo(name, STAMP)
            info.compress_type = zipfile.ZIP_DEFLATED
            package.writestr(info, data, compresslevel=9)
    return target.stat().st_size, hashlib.sha256(target.read_bytes()).hexdigest()


if __name__ == "__main__":
    size, digest = build()
    print(f"{TARGET}\nsize: {size}\nsha256: {digest}")

"""Build the "ngành → trường/khoa" table for all 68 programmes of the 2026 admissions catalogue.

Source of the unit for each programme: the CTSV handbook article "Lịch nộp hồ sơ nhập học 25 - 28/8/2026"
(tb-lich-nop-ho-so-nhap-hoc-2026, ctsv.hust.edu.vn), whose schedule lines read "Sinh viên Trường Kinh tế (chương
trình EM1, EM2, ...) nộp hồ sơ". Programme names and the catalogue order come from the 2026 admissions catalogue
already imported (hd-danh-muc-ctdt-2026). Nothing is inferred: every code must appear exactly once in the schedule,
and the schedule must cover exactly the catalogue's codes.

    .venv\\Scripts\\python.exe -X utf8 scripts/importers/import_hd-nganh-truong-khoa-2026.py
"""

from pathlib import Path
import hashlib
import json
import re
import sys
import unicodedata

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-nganh-truong-khoa-2026"
SCHEDULE = "tb-lich-nop-ho-so-nhap-hoc-2026"
CATALOGUE = "hd-danh-muc-ctdt-2026"
LABEL = "Ngành nào thuộc trường/khoa nào (68 chương trình tuyển sinh 2026)"
UNIT = re.compile(r"((?:Trường|Khoa) [^(),]+?) \((?:chương trình|chương) ([A-Z0-9, -]+)\)")
FULL_NAME = {"Trường CNTT&TT": "Trường CNTT&TT (Công nghệ Thông tin và Truyền thông)"}


def schedule_units() -> dict[str, list[str]]:
    folder = ROOT / "data/corpus_sources" / SCHEDULE
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    assert hashlib.sha256((folder / "source.html").read_bytes()).hexdigest() == meta["sha256"]
    text = unicodedata.normalize("NFC", (folder / "extracted.txt").read_text(encoding="utf-8"))
    units: dict[str, list[str]] = {}
    for unit, codes in UNIT.findall(text):
        units.setdefault(" ".join(unit.split()), []).extend(c.strip() for c in codes.split(","))
    every = [c for codes in units.values() for c in codes]
    assert len(every) == len(set(every)), "a code is listed twice"
    return units


def catalogue_names() -> dict[str, str]:
    path = ROOT / "data/corpus_updates" / CATALOGUE / f"{CATALOGUE}__07_chuong_trinh.md"
    names = {}
    for line in path.read_text(encoding="utf-8").splitlines():
        cells = [c.strip() for c in line.strip().strip("|").split("|")]
        if len(cells) >= 4 and cells[0].isdigit() and re.fullmatch(r"[A-Z]+[A-Z0-9-]*", cells[3]):
            names[cells[3]] = cells[1]
    assert len(names) == 68, len(names)
    return names


def main():
    units, names = schedule_units(), catalogue_names()
    listed = {c for codes in units.values() for c in codes}
    assert listed == set(names), (sorted(listed - set(names)), sorted(set(names) - listed))
    meta = json.loads((ROOT / "data/corpus_sources" / SCHEDULE / "meta.json").read_text(encoding="utf-8"))
    note = ("Ghi chú biên tập: trường/khoa của từng chương trình lấy theo bài sổ tay CTSV \"Lịch nộp hồ sơ nhập học 25 - 28/8/2026\" "
            "(sinh viên K71 nộp hồ sơ theo trường/khoa và chương trình); tên chương trình theo danh mục tuyển sinh 2026 "
            "của Đại học.")
    overview = [[FULL_NAME.get(u, u), str(len(c)), ", ".join(c)] for u, c in units.items()]
    sections = [f"## Các trường, khoa và mã chương trình mỗi đơn vị quản lý — {LABEL}\n\n"
                + md_table(["Trường/Khoa", "Số chương trình", "Mã chương trình"], overview) + "\n\n" + note]
    for unit, codes in units.items():
        full = FULL_NAME.get(unit, unit)
        rows = [[code, names[code]] for code in codes]
        sections.append(f"## {full} quản lý những ngành, chương trình nào — {LABEL}\n\n"
                        f"Các chương trình đào tạo đại học thuộc {full}:\n\n"
                        + md_table(["Mã xét tuyển", "Tên chương trình (danh mục tuyển sinh 2026)"], rows)
                        + "\n\n" + note)
    front = {
        "source_id": SID, "title": LABEL, "doc_type": "huong_dan", "decision_number": None, "issued_on": None,
        "effective_from": None, "supersedes": [], "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"], "linked_from": None, "retrieved_on": meta["retrieved_on"],
        "verification": "trang_web",
        "scope": f"Bảng trường/khoa → chương trình, ghép từ {SCHEDULE} (đơn vị) và {CATALOGUE} (tên chương trình).",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(SID, {u: len(c) for u, c in units.items()})


if __name__ == "__main__":
    main()

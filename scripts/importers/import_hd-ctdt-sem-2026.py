"""Import the Trường Kinh tế one-page study plans (fetch_sem_ctdt.py) with _sem_plan: per programme, the semester grid
(Year/Semester rows, each cell's course lines verbatim) and the concentration and internship course tables.

Four grid cells are laid out so that a reader cannot pair a code with its name from positions alone; FIXES states
each one as seen on the page image (verify.md), and asserts the machine reading it replaces.

    .venv\\Scripts\\python.exe -X utf8 scripts/importers/import_hd-ctdt-sem-2026.py
"""

from pathlib import Path
import hashlib
import json
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._sem_plan import read
from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-sem-2026"
LABEL = "Kế hoạch học tập chuẩn Trường Kinh tế (sem.hust.edu.vn)"
NAMES = {"EM1": "Quản lý Năng lượng", "EM3": "Quản trị Kinh doanh", "EM5": "Tài chính - Ngân hàng",
         "EM-E14": "Logistics và Quản lý chuỗi cung ứng", "EM-E17": "Kế toán (chương trình tiên tiến)"}
# file -> {machine-read column (items joined by " ;; "): column as on the page image}
FIXES = {
    "em5_k70.pdf": {  # "(2TC)" sits under EM4542 (x 465), not after EM3417's "(3TC)"
        "EM3130 - Kinh tế lượng/Econometrics (3TC) ;; EM3417 - Quản trị sản xuất/ Operations Management (3TC) (2TC) ;; "
        "EM4528 - Bảo hiểm/Insurance (2TC)":
            "EM3130 - Kinh tế lượng/Econometrics (3TC) ;; EM3417 - Quản trị sản xuất/ Operations Management (3TC) ;; "
            "EM4528 - Bảo hiểm/Insurance (2TC)",
        "EM4542 - Thuế và Hệ thống thuế/Tax and Taxation System ;; Tự chọn định hướng/Concentration - 3TC/Credits":
            "EM4542 - Thuế và Hệ thống thuế/Tax and Taxation System (2TC) ;; Tự chọn định hướng/Concentration - 3TC/Credits",
    },
    "em-e14_k70.pdf": {  # the code stands at the right edge, its name on the next line at the left
        "EM1100 - Principles of Microeconomic Introduction to the Major of Logistics & SCM":
            "EM1100 - Principles of Microeconomic ;; EM1420E - Introduction to the Major of Logistics & SCM",
        "EM1420E -": None,
        "EM4480E - Graduation Internship Graduation Thesis": "EM4480E - Graduation Internship",
        "EM4451E -": "EM4451E - Graduation Thesis",
        "Complementary": "Complementary Electives 4 credits",
        "4 credits": None,
        "Electives": None,
    },
}


def fixed(fixes, columns):
    """Columns with the page-image readings of FIXES applied; used entries are removed from `fixes`."""
    out = []
    for items in columns:
        key = " ;; ".join(items)
        if key in fixes:
            value = fixes.pop(key)
            if value is not None:
                out.append(value.split(" ;; "))
        else:
            out.append(items)
    return out


def semester_name(text):
    year, term = re.fullmatch(r"Year (\d+) Semester (\d+)", text).groups()
    return f"Năm {year}, học kỳ {term}"


def main():
    folder = ROOT / "data/corpus_sources" / SID
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    sections, unused = [], {}
    for name, info in meta["files"].items():
        path = folder / "files" / name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == info["sha256"], name
        code, cohort = info["programme"], info["cohort"]
        plan, tables, notes, text = read(path)
        title = f"{code} {NAMES[code]}"
        rows, remaining = [], dict(FIXES.get(name, {}))
        for semester, columns in plan:
            columns = fixed(remaining, columns)
            rows.append([semester_name(semester), " · ".join("; ".join(items) for items in columns)])
        unused.update({f"{name}: {k}": v for k, v in remaining.items()})
        sections.append(f"## {title}: kế hoạch học tập chuẩn {cohort} theo học kỳ — {LABEL}\n\n"
                        + md_table(["Năm, học kỳ", "Khối kiến thức và học phần (nguyên văn, các cột của ô cách nhau bởi \"·\")"], rows)
                        + "\n\nGhi chú biên tập: \"GIÁO DỤC ĐẠI CƯƠNG/GDĐC\" kèm mã là các học phần đại cương của kỳ; "
                          "\"Tự chọn định hướng/Concentration\" và \"Học phần bổ trợ/Complementary Electives\" ghi số tín chỉ "
                          "chọn trong kỳ, danh sách ở các bảng định hướng dưới.")
        groups = {}
        for label, header, row in tables:
            groups.setdefault((label, tuple(header)), []).append(row)
        for (label, header), body in groups.items():
            width = len(header)
            body = [[v or "—" for v in r] + ["—"] * (width - len(r)) for r in body]
            heading = label or "Học phần"
            sections.append(f"## {title}: {heading} ({cohort}) — {LABEL}\n\n"
                            + md_table(list(header), body)
                            + ("\n\nChú giải: \"—\" là ô để trống trên bản PDF." if any("—" in r for r in body) else ""))
        for note in notes:
            sections.append(f"## {title}: ghi chú trên kế hoạch học tập ({cohort}) — {LABEL}\n\n{note}")
        flat = " ".join(text.split())
        for section in sections[-1 - len(groups) - len(notes):]:
            for number in re.findall(r"\d+(?:[.,]\d+)*", section.split("\n", 1)[1]):
                assert number in flat, (name, number)
    assert not unused, unused
    front = {
        "source_id": SID, "title": LABEL, "doc_type": "huong_dan", "decision_number": None, "issued_on": None,
        "effective_from": None, "supersedes": [], "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None, "programs": None},
        "source_url": meta["url"], "linked_from": None, "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Kế hoạch học tập chuẩn một trang của EM1, EM3, EM5, EM-E14 (K70) và EM-E17 (từ K71), file Google Drive "
                 "được trang chương trình trên sem.hust.edu.vn dẫn link; lưới học kỳ và các bảng định hướng, thực tập.",
    }
    write_update(SID, "07_chuong_trinh", front, sections)
    print(SID, len(sections), "sections")


if __name__ == "__main__":
    main()

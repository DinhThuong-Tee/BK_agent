"""Import SoICT courses (codes IT…) from the programme books fetched by scripts/fetch_soict_ctdt.py.

Decision 24b (14/11/2026): import the course list and the course outlines of the programme books,
validity "chua_xac_nhan_hieu_luc", stating the year printed on each cover.

Per book:
- course list ("Danh mục học phần và kế hoạch học tập chuẩn"), IT codes only: code, name, credits and the
  standard semester. Read from word positions: the credit token(s) on the code's line ("3(3-1-0-6)",
  "2 (2-0-0-4)", or "3(0-0-6-" + "12)" on the next line) and the numbers/"x" right of it, mapped to the
  nearest semester header column. The name is taken from the book's own outline of that code; codes
  without an outline take the list cell, or NAME_FIXES (copied from the page image) where the cell text
  runs into a neighbouring row.
- course outlines ("Mô tả tóm tắt học phần"), IT codes only: title line, the four bullets (credits,
  prerequisite, pre-courses, corequisite), "Mục tiêu" and "Nội dung" (Vietnamese; English repeats are
  dropped). Identical outlines in several books are written once, naming every programme. Each outline
  section starts with the code's standard semester taken from the same book's course list
  ("Kỳ học chuẩn (theo bảng danh mục của quyển): KHMT: kỳ 4; …"), so one passage answers name, credits
  and semester.
The DS-AI page links a one-page overview; its text is imported as one section.
"""

from collections import defaultdict
from pathlib import Path
import json
import re
import sys
import unicodedata

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import md_table, write_update

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-hoc-phan-soict-2026"
FOLDER = ROOT / "data/corpus_sources" / SID
TOPIC = "30_hoc_phan_soict"
LIST_ROWS = 14  # course-list rows per section
SHORT = {"it1": "KHMT", "it2": "KTMT", "e10": "DS-AI", "e15": "An toàn KGS", "tn": "Tài năng KHMT",
         "vp": "Việt-Pháp", "gict": "Global ICT", "hedspi": "HEDSPI"}  # short programme names for headings
CODE = re.compile(r"^IT\d{4}[A-Z]?$")
ANY_CODE = re.compile(r"^[A-Z]{2,3}\d{4}[A-Z]?$")
FULL = re.compile(r"^\d+\(\d+-\d+-\d+-\d+\)$")
PART = re.compile(r"^\(\d+-\d+-\d+-\d+\)$")
WRAP = re.compile(r"^\d+\(\d+-\d+-\d+-$")
# (book, code) -> name as printed in the course list (page image): the list cell text runs into the
# neighbouring row's English name or a group label.
NAME_FIXES = {
    ("it2", "IT3020"): "Toán rời rạc (Discrete Math)",
    ("it2", "IT4991"): "Thực tập kỹ thuật (Engineering Internship)",
    ("vp", "IT3283"): "Kiến trúc máy tính (Computer Architecture)",
    ("vp", "IT4079"): "Ngôn ngữ và phương pháp dịch (Languages and Compilers)",
    ("vp", "IT4785"): "Phát triển ứng dụng cho thiết bị di động (Mobile Programming)",
    ("vp", "IT4441"): "Giao diện và trải nghiệm người dùng (User Interface and User Experience)",
    ("vp", "IT4443"): "Trí tuệ nhân tạo tạo sinh (Gen AI)",
    ("vp", "IT4735"): "IoT và ứng dụng (IoT and Applications)",
    ("vp", "IT4991"): "Thực tập kỹ thuật (Engineering Internship)",
    ("vp", "IT4124"): "Đồ án tốt nghiệp (Bachelor Thesis)",
    ("vp", "IT4756"): "Thương mại điện tử (E-commerce)",
}


def nfc(text):
    return unicodedata.normalize("NFC", text or "")


def course_list(path):
    rows_out, heads, inlist = [], None, False
    with pdfplumber.open(path) as pdf:
        for i, page in enumerate(pdf.pages):
            text = page.extract_text() or ""
            if "Course list" in text and "Standard schedule" in text:
                inlist = True
            if not inlist:
                continue
            words = page.extract_words()
            lines = defaultdict(list)
            for w in words:
                lines[round(w["top"])].append(w)
            for ws in lines.values():
                digits = sorted([w for w in ws if re.fullmatch(r"[1-9]|10", w["text"])], key=lambda w: w["x0"])
                if len(digits) >= 7 and [int(w["text"]) for w in digits][:3] == [1, 2, 3]:
                    heads = [((w["x0"] + w["x1"]) / 2, int(w["text"])) for w in digits]
            if heads is None:
                continue
            found = []
            for w in words:
                if not ANY_CODE.match(w["text"]):
                    continue
                row = sorted([v for v in words if abs(v["top"] - w["top"]) < 3 and v["x0"] > w["x1"]],
                             key=lambda v: v["x0"])
                credit = start = end = None
                # Credits wrapped over two lines ("3(0-0-6-" just above the code line, "12)" just below).
                wrapped = [v for v in words if WRAP.match(v["text"]) and -10 < v["top"] - w["top"] < 3 and v["x0"] > w["x1"]]
                if wrapped:
                    a = wrapped[0]
                    below = [v for v in words if 0 < v["top"] - w["top"] < 12 and abs(v["x0"] - a["x0"]) < 20
                             and re.fullmatch(r"\d+\)", v["text"])]
                    assert len(below) == 1, (path.name, w["text"])
                    credit, start, end = a["text"] + below[0]["text"], a["x0"], max(a["x1"], below[0]["x1"])
                for a, b in ([] if credit else zip(row, row[1:] + [None])):
                    if FULL.match(a["text"]):
                        credit, start, end = a["text"], a["x0"], a["x1"]
                        break
                    if b and re.fullmatch(r"\d+", a["text"]) and PART.match(b["text"]):
                        credit, start, end = a["text"] + " " + b["text"], a["x0"], b["x1"]
                        break
                    if WRAP.match(a["text"]):
                        below = [v for v in words if 3 < v["top"] - a["top"] < 16 and abs(v["x0"] - a["x0"]) < 12
                                 and re.fullmatch(r"\d+\)", v["text"])]
                        assert len(below) == 1, (path.name, w["text"])
                        credit, start, end = a["text"] + below[0]["text"], a["x0"], a["x1"]
                        break
                sems = []
                if credit:
                    for v in row:
                        if v["x0"] > end and re.fullmatch(r"\d+|x", v["text"]):
                            cx = (v["x0"] + v["x1"]) / 2
                            distance, n = min((abs(cx - h), n) for h, n in heads)
                            if distance < 15:
                                sems.append(n)
                found.append({"page": i + 1, "code": w["text"], "top": w["top"], "x1": w["x1"],
                              "start": start, "credit": credit, "sems": sems})
            found.sort(key=lambda r: r["top"])
            for k, r in enumerate(found):
                lo = (found[k - 1]["top"] + r["top"]) / 2 if k else r["top"] - 40
                hi = (found[k + 1]["top"] + r["top"]) / 2 if k + 1 < len(found) else r["top"] + 40
                if r["start"]:
                    name = sorted([v for v in words if r["x1"] + 3 < v["x0"] and v["x1"] < r["start"] - 3
                                   and lo < v["top"] < hi], key=lambda v: (round(v["top"]), v["x0"]))
                    r["cell"] = nfc(" ".join(v["text"] for v in name))
                rows_out.append(r)
            if re.search(r"4\.\s*Mô tả tóm tắt|Course Outlines", text) and rows_out and i > 3:
                break
    return [r for r in rows_out if CODE.match(r["code"])]


HEAD = re.compile(r"(?m)^(IT\d{4}[A-Z]?)\s+(\S.*)$")


def outlines(text):
    starts = [m.end() for m in re.finditer(r"Mô tả tóm tắt học phần|Course Outlines", text)]
    body = text[starts[-1]:]
    heads = [m for m in re.finditer(r"(?m)^([A-Z]{2,3}\d{4}[A-Z]?)\s+(\S.*)$", body)
             if any(l.strip().startswith("- Khối lượng") for l in body[m.end():m.end() + 400].split("\n")[:4])]
    out = []
    for k, m in enumerate(heads):
        if not CODE.match(m.group(1)):
            continue
        block = body[m.start():heads[k + 1].start() if k + 1 < len(heads) else len(body)]
        lines = [l.rstrip() for l in block.split("\n") if not re.fullmatch(r"\s*\d{1,3}\s*", l)]
        i = next(j for j, l in enumerate(lines) if l.strip().startswith("- Khối lượng"))
        title = " ".join(" ".join(lines[:i]).split())
        bullets, j = [], i
        while j < len(lines) and lines[j].strip().startswith("- "):
            bullets.append(lines[j].strip())
            j += 1
        rest = "\n".join(lines[j:])

        def part(label, stops):
            mm = re.search(r"(?m)^" + label + r"\s*:?(.*?)(?=^(?:" + "|".join(stops) + r")\s*:|\Z)", rest, re.S)
            return " ".join(mm.group(1).split()) if mm else None
        goal = part("Mục tiêu", ["Objectives?", "Nội dung", "Contents?", "Mô tả", "Description"])
        content = part("Nội dung", ["Contents?", "Mục tiêu", "Objectives?", "Description"])
        out.append({"code": m.group(1), "title": title, "bullets": bullets, "goal": goal, "content": content})
    return out


def check_numbers(section, text):
    page = re.sub(r"\s+", " ", text)
    for line in section.splitlines():
        if line.startswith(("## ", "Ghi chú biên tập:")):
            continue
        for number in re.findall(r"\d+(?:[.,/]\d+)*", line):
            assert number in page, (number, line)


def main():
    meta = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8"))
    texts = dict(re.findall(r"===== BOOK (\w+): .*? =====\n(.*?)(?=\n===== BOOK |\Z)",
                            (FOLDER / "extracted.txt").read_text(encoding="utf-8"), re.S))
    sections, list_sections, shared, semesters = [], [], {}, {}
    for key, book in meta["books"].items():
        if "sha256" not in book:
            continue
        text = texts[key]
        cover = re.search(r"CHƯƠNG TRÌNH GIÁO DỤC ĐẠI HỌC(?: \d{4})?", book["cover"])
        where = (f"quyển CTĐT \"{book['pdf'].rsplit('/', 1)[-1]}\" ({book['programme']}; bìa ghi "
                 f"\"{cover.group(0) if cover else book['cover'][:60]}\")")
        if key == "e10":
            body = text.strip()
            section = (f"## Cấu trúc khối kiến thức và số tín chỉ — CTĐT {SHORT[key]}\n\n{body}\n\n"
                       f"Ghi chú biên tập: trang PDF 1 trang \"Thông tin tổng quan\" liên kết từ trang chương trình DS-AI; "
                       "không có danh mục và mô tả học phần. Câu về \"quy định 119/QĐ-ĐHBK-ĐT\" (IELTS 5.5) là quy định "
                       "ngoại ngữ khóa cũ (K65, nguồn qd119-2021); quy định hiện hành theo khóa: hd-ngoaingu-k68-2024, hd-ngoaingu-k71-2026.")
            check_numbers(section, text)
            sections.append(section)
            continue
        outl = outlines(text)
        names = {o["code"]: re.sub(r"^IT\d{4}[A-Z]?\s+", "", o["title"]) for o in outl}
        rows, fixed, seen = [], [], set()
        for r in course_list(FOLDER / "files" / f"{key}.pdf"):
            name = names.get(r["code"])
            if not name:
                name = NAME_FIXES.get((key, r["code"])) or r.get("cell")
                if (key, r["code"]) in NAME_FIXES:
                    fixed.append(r["code"])
            sem = ", ".join(str(s) for s in r["sems"]) or "—"
            row = [r["code"], name or "—", r["credit"] or "—", sem]
            if tuple(row) in seen:
                continue
            seen.add(tuple(row))
            rows.append(row)
            if sem != "—":
                semesters.setdefault((key, r["code"]), set()).add(sem)
        assert rows, key
        for k in range(0, len(rows), LIST_ROWS):
            part = rows[k:k + LIST_ROWS]
            section = (f"## Danh mục học phần mã IT ({part[0][0]}–{part[-1][0]}) — CTĐT {SHORT[key]}\n\n"
                       f"Chương trình: {book['programme']}.\n\n"
                       + md_table(["Mã học phần", "Tên học phần", "Khối lượng", "Kỳ học chuẩn"], part)
                       + f"\n\nGhi chú biên tập: trích từ bảng \"Danh mục học phần và kế hoạch học tập chuẩn\" của {where}; "
                       "chỉ học phần mã IT. Kỳ học chuẩn là cột kỳ có ghi số tín chỉ hoặc dấu \"x\"; \"—\" = bảng không ghi kỳ "
                       "(học phần tự chọn trong danh mục). Tên lấy từ phần mô tả học phần của cùng quyển"
                       + (f"; tên {', '.join(fixed)} chép tay từ ảnh bảng" if fixed and k == 0 else "") + ".")
            check_numbers(section, text)
            list_sections.append(section)
        for o in outl:
            assert o["goal"] and o["content"] or o["code"] in ("IT4995", "IT4785E", "IT4630E"), (key, o["code"])
            body = "\n".join(o["bullets"])
            if o["goal"]:
                body += f"\n\nMục tiêu: {o['goal']}"
            if o["content"]:
                body += f"\n\nNội dung: {o['content']}"
            check_numbers(body, text)
            entry = shared.setdefault((o["code"], body), {"title": o["title"], "programmes": [], "books": [], "keys": []})
            entry["programmes"].append(SHORT[key])
            entry["books"].append(where)
            entry["keys"].append(key)
    for (code, body), entry in sorted(shared.items()):
        programmes = ", ".join(entry["programmes"])
        # Standard semester of this code in each programme's own course list (same book).
        sem = [f"{SHORT[k]}: kỳ {' hoặc '.join(sorted(semesters[(k, code)]))}" for k in entry["keys"] if (k, code) in semesters]
        lead = f"Kỳ học chuẩn (theo bảng danh mục của quyển): {'; '.join(sem)}.\n\n" if sem else ""
        sections.append(f"## {entry['title']} — mô tả học phần, CTĐT {programmes}\n\n{lead}{body}\n\n"
                        f"Ghi chú biên tập: trích phần \"Mô tả tóm tắt học phần\" của {' và '.join(entry['books'])}; "
                        "bỏ đoạn tiếng Anh lặp lại (Objectives/Content)"
                        + ("; dòng \"Kỳ học chuẩn\" lấy từ bảng danh mục học phần của cùng quyển" if sem else "") + ".")
    front = {
        "source_id": SID,
        "title": "Học phần SoICT trong các quyển CTĐT cử nhân",
        "doc_type": "huong_dan",
        "decision_number": None,
        "issued_on": None,
        "effective_from": None,
        "supersedes": [],
        "validity": "chua_xac_nhan_hieu_luc",
        "applies_to": {"level": ["dai_hoc"], "cohorts": None,
                       "programs": "các chương trình cử nhân của Trường CNTT&TT (SoICT)"},
        "source_url": meta["url"],
        "linked_from": None,
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": ("Học phần mã IT trong các quyển CTĐT liên kết từ trang chương trình của SoICT. Bìa các quyển ghi "
                  "\"Chương trình giáo dục đại học 2017\" (KHMT, KTMT, Tài năng KHMT), \"2020\" (Việt-Pháp, Global ICT, "
                  "HEDSPI) hoặc không ghi năm (An toàn không gian số), dù tên file ghi K70/2025; chưa xác nhận khóa áp dụng."),
    }
    write_update(SID, TOPIC, front, list_sections + sections)
    print(f"{SID}: {len(list_sections)} list sections, {len(sections)} other sections")


if __name__ == "__main__":
    main()

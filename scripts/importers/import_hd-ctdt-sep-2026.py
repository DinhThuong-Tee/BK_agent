"""Import Khoa Vật lý Kỹ thuật: the three undergraduate programme pages (admission code, link to the curriculum) and
the curriculum pages they link to (fetch_sep_ctdt.py), with _ctdt_pdf.

Each curriculum page has an overview table by knowledge block and a detailed course table with planned semesters.
The pages do not say which cohorts the detailed tables apply to (the PH1 page labels its overview "K69" and has an
empty "từ K70" heading), so the document is marked chua_xac_nhan_hieu_luc and every section says so.
"""

from pathlib import Path
import hashlib
import json
import re
import sys
import unicodedata

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import NAMES, html_sections, html_table_rows, main
from scripts.importers._vn_pdf import md_table

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-sep-2026"
FOLDER = ROOT / "data/corpus_sources" / SID
LABEL = "Chương trình đào tạo Khoa Vật lý Kỹ thuật (sep.hust.edu.vn)"
COHORT_NOTE = ("Ghi chú biên tập: trang khung chương trình của khoa không ghi bảng này áp dụng cho khóa nào; "
               "cần đối chiếu với khoa hoặc Ban Đào tạo cho khóa của mình.")


def soup_of(name, meta):
    raw = (FOLDER / "files" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["pages"][name]["sha256"], name
    return BeautifulSoup(raw.decode("utf-8"), "html.parser")


def text_of(node) -> str:
    return unicodedata.normalize("NFC", " ".join(node.get_text(" ").split()))


def programme_list(meta):
    rows = []
    for name, info in meta["pages"].items():
        if info["kind"] != "programme":
            continue
        box = soup_of(name, meta).select_one(".entry-content")
        text = text_of(box)
        codes = set(re.findall(r"MÃ XÉT TUYỂN: (PH\d)", text))
        assert codes == {info["programme"]}, (name, codes)
        khung = [a["href"] for a in box.find_all("a", href=True) if text_of(a) == "Khung CTĐT"]
        assert len(khung) == 1, (name, khung)
        rows.append([info["programme"], NAMES[info["programme"]], info["url"], khung[0]])
    return (f"## Khoa Vật lý Kỹ thuật: các chương trình đào tạo đại học và mã — {LABEL}\n\n"
            "Theo các trang chương trình đào tạo đại học của Khoa Vật lý Kỹ thuật (mỗi trang ghi \"MÃ XÉT TUYỂN\"), "
            "khoa quản lý các chương trình sau:\n\n"
            + md_table(["Mã xét tuyển", "Ngành", "Trang giới thiệu chương trình", "Trang khung chương trình"], rows))


def curriculum(meta):
    sections = []
    for name, info in meta["pages"].items():
        if info["kind"] != "curriculum":
            continue
        code = info["programme"]
        soup = soup_of(name, meta)
        box = soup.select_one(".entry-content")
        title = text_of(soup.find("h1"))
        overview, detail = box.find_all("table")
        rows = html_table_rows(overview)
        caption = text_of(overview.find_previous("h3"))
        for row in rows[1:]:
            for number in re.findall(r"\d+", " ".join(row)):
                assert number in text_of(box), (code, number)
        sections.append(f"## {code} {NAMES[code]}: khối kiến thức và số tín chỉ ({title}) — {LABEL}\n\n"
                        f"Bảng \"{caption}\" trên trang khung chương trình:\n\n"
                        + md_table(rows[0], rows[1:]) + "\n\n" + COHORT_NOTE)
        for part in html_sections(html_table_rows(detail), code, title, LABEL, box.get_text(" ")):
            sections.append(part + "\n\n" + COHORT_NOTE)
    return sections


if __name__ == "__main__":
    meta = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8"))
    main(SID, LABEL,
         "Danh sách 3 chương trình đại học của Khoa Vật lý Kỹ thuật (PH1, PH2, PH3) và bảng khung chương trình trên "
         "web của từng ngành (tổng quan theo khối kiến thức và danh sách học phần theo kỳ); trang không ghi khóa áp dụng.",
         validity="chua_xac_nhan_hieu_luc", extra=[programme_list(meta)] + curriculum(meta))

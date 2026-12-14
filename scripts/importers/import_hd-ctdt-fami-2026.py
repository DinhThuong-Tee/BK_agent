"""Import Khoa Toán - Tin: its undergraduate programme list, the curriculum tables it publishes as web pages (MI1,
MI2 from K70; MI-E22 from K71) and the TROY-IT curriculum PDF (fetch_fami_ctdt.py), with _ctdt_pdf.

The list page names the programmes but not their admission codes; the codes are those of the 2026 admissions
catalogue (hd-danh-muc-ctdt-2026) for the same programmes, as the table says.
"""

from pathlib import Path
import hashlib
import json
import sys
import unicodedata

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import html_sections, html_table_rows, main
from scripts.importers._vn_pdf import md_table

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-fami-2026"
FOLDER = ROOT / "data/corpus_sources" / SID
LABEL = "Chương trình đào tạo Khoa Toán - Tin (fami.hust.edu.vn)"
CATALOGUE = {  # programme name on the list page -> (code, name in the 2026 admissions catalogue)
    "Chương trình Đào tạo Toán Tin": ("MI1", "Toán-Tin"),
    "Chương trình Hệ thống thông tin quản lý": ("MI2", "Hệ thống Thông tin quản lý"),
    "CTĐT Khoa học tính toán cho các hệ thống thông minh": ("MI-E22", "Khoa học tính toán cho các hệ thống thông minh (mới)"),
    "Chương trình Khoa học máy tính – ĐH TROY": ("TROY-IT", "Khoa học Máy tính - ĐH Troy (Hoa Kỳ, do ĐH Troy cấp bằng)"),
}


def soup_of(name, meta):
    raw = (FOLDER / "files" / name).read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["pages"][name]["sha256"], name
    return BeautifulSoup(raw.decode("utf-8"), "html.parser")


def programme_list(meta):
    soup = soup_of("dao-tao-dai-hoc.html", meta)
    found = {}
    for a in soup.find_all("a", href=True):
        text = unicodedata.normalize("NFC", " ".join(a.get_text(" ").split()))
        if text in CATALOGUE and "/dao-tao-dai-hoc/" in a["href"]:
            found[text] = a["href"] if a["href"].startswith("http") else "https:" + a["href"]
    assert set(found) == set(CATALOGUE), found
    rows = [[text, CATALOGUE[text][0], CATALOGUE[text][1], url] for text, url in found.items()]
    return (f"## Khoa Toán - Tin: các chương trình đào tạo đại học và mã — {LABEL}\n\n"
            "Theo trang \"Đào tạo đại học\" của Khoa Toán - Tin, khoa quản lý các chương trình sau:\n\n"
            + md_table(["Chương trình (như trên trang)", "Mã xét tuyển", "Tên trong danh mục tuyển sinh 2026", "Trang chương trình"], rows)
            + "\n\nGhi chú biên tập: trang khoa không ghi mã xét tuyển; mã lấy từ danh mục tuyển sinh 2026 của Đại học "
              "(hd-danh-muc-ctdt-2026) theo tên chương trình.")


def curriculum_tables(meta):
    sections = []
    for name, info in meta["pages"].items():
        if info["programme"] is None:
            continue
        soup = soup_of(name, meta)
        box = soup.select_one(".article-content")
        title = unicodedata.normalize("NFC", " ".join(soup.select_one("h1").get_text(" ").split()))
        for table in box.find_all("table"):
            sections += html_sections(html_table_rows(table), info["programme"], title, LABEL, box.get_text(" "))
    return sections


if __name__ == "__main__":
    meta = json.loads((FOLDER / "meta.json").read_text(encoding="utf-8"))
    main(SID, LABEL,
         "Danh sách 4 chương trình của trang đào tạo đại học Khoa Toán - Tin; bảng khung chương trình trên web của MI1, MI2 "
         "(cho các khóa từ K70) và MI-E22 (từ K71); chương trình TROY-IT theo catalog 2023–2024 của ĐH Troy.",
         extra=[programme_list(meta)] + curriculum_tables(meta))

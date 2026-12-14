"""Import older curriculum versions (fetch_ctdt_ban_cu.py) with _ctdt_pdf: IT2 (2017), IT-E6 (2020), MS5 (2020) books
and the FL2 (IPE) programme page tables. Every heading carries "bản cũ" and the programme year; validity stays
"chua_xac_nhan_hieu_luc" because no page says which cohorts still follow them.
"""

from pathlib import Path
import hashlib
import json
import sys

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import NAMES, html_sections, html_table_rows, main

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-ban-cu-2026"
LABEL = "Chương trình đào tạo bản cũ còn công khai (SoICT, Trường Vật liệu, Khoa Ngoại ngữ)"
NAMES.update({"IT2": "CNTT: Kỹ thuật Máy tính", "IT-E6": "Công nghệ Thông tin Việt - Nhật", "MS5": "Kỹ thuật In",
              "FL2": "Tiếng Anh chuyên nghiệp quốc tế (IPE)"})


def fl2_sections(meta):
    folder = ROOT / "data/corpus_sources" / SID
    sections = []
    for name, info in meta["pages"].items():
        raw = (folder / "files" / name).read_bytes()
        assert hashlib.sha256(raw).hexdigest() == info["sha256"], name
        soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
        tables = soup.find_all("table")
        page_text = soup.get_text(" ")
        title = "bản cũ: bảng học phần trên trang ngành FL2 (mã lý luận chính trị trước 2021)"
        for table in tables:
            sections += html_sections(html_table_rows(table), info["programme"], title, LABEL, page_text)
    return sections


if __name__ == "__main__":
    meta = json.loads((ROOT / "data/corpus_sources" / SID / "meta.json").read_text(encoding="utf-8"))
    main(SID, LABEL,
         "Phiên bản cũ, còn là văn bản công khai duy nhất của ngành: IT2 (Chương trình giáo dục đại học 2017), IT-E6 "
         "(2020), MS5 (chương trình tích hợp 2020, file 03.03.2022) chỉ phần danh mục học phần; FL2 (IPE) bảng thông "
         "tin và bảng học phần trên trang ngành. Không trang nào ghi khóa nào còn áp dụng.",
         validity="chua_xac_nhan_hieu_luc", extra=fl2_sections(meta))

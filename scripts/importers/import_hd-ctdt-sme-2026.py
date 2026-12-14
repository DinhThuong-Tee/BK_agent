"""Import Trường Cơ khí: the khoa → programme table of its 2026 admissions page, and the curriculum PDFs
(fetch_sme_ctdt.py) with _ctdt_pdf.

The admissions table uses row spans (one khoa or field over several programmes); every spanned value is repeated on
each row it covers, as the corpus data rules require.
"""

from pathlib import Path
import hashlib
import json
import sys
import unicodedata

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import main
from scripts.importers._vn_pdf import md_table

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-sme-2026"
LABEL = "Chương trình đào tạo Trường Cơ khí (sme.hust.edu.vn)"


def cell_text(td):
    return unicodedata.normalize("NFC", " ".join(td.get_text(" ").split()))


def expand(table):
    """Rows of an HTML table with rowspan/colspan cells repeated on every row/column they cover."""
    grid, pending = [], {}  # pending: column -> (text, rows left)
    for tr in table.find_all("tr"):
        row, col = [], 0
        cells = tr.find_all(["td", "th"])
        while cells or col in pending:
            if col in pending:
                text, left = pending[col]
                row.append(text)
                pending[col] = (text, left - 1)
                if left - 1 == 0:
                    del pending[col]
                col += 1
                continue
            td = cells.pop(0)
            text = cell_text(td)
            for _ in range(int(td.get("colspan", 1))):
                if int(td.get("rowspan", 1)) > 1:
                    pending[col] = (text, int(td["rowspan"]) - 1)
                row.append(text)
                col += 1
        grid.append(row)
    return grid


def admissions_section():
    folder = ROOT / "data/corpus_sources" / SID
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    raw = (folder / "files" / "tuyen-sinh-2026.html").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["page"]["sha256"]
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    body = soup.select_one("#news-bodyhtml")
    grid = expand(body.find("table"))
    header, rows = grid[0], [r for r in grid[1:] if any(r)]
    assert all(len(r) == len(header) for r in rows), [len(r) for r in rows]
    page_text = cell_text(body)
    for row in rows:
        for value in row:
            assert value in page_text, value
    return (f"## Trường Cơ khí: các khoa, ngành và chương trình đào tạo, mã xét tuyển, chỉ tiêu 2026 — {LABEL}\n\n"
            "Theo trang \"Ngành – chương trình tuyển sinh năm 2026\" của Trường Cơ khí: Trường Cơ khí gồm 4 khoa đào tạo "
            "(Cơ khí Chế tạo máy, Cơ điện tử, Cơ khí động lực, Năng lượng nhiệt).\n\n"
            + md_table(header, rows)
            + "\n\nGhi chú biên tập: chỉ tiêu ở bảng này là của trang Trường Cơ khí; danh mục tuyển sinh chung của Đại học "
              "(hd-danh-muc-ctdt-2026) có thể ghi khác (vd. ME2: 560). Ô gộp nhiều hàng trên trang được lặp lại ở mỗi hàng; \"—\" là ô để trống trên trang.")


if __name__ == "__main__":
    main(SID, LABEL,
         "Bảng khoa → chương trình của trang tuyển sinh 2026 Trường Cơ khí; khung chương trình hiện hành (phụ lục áp dụng từ "
         "khóa 70) của ME1, ME-GU, TE3, TE-EP; bản mô tả chương trình 4 trang (không ghi khóa) của ME2, HE1; ME-NUT áp dụng "
         "từ K69 (quyết định bản chưa ghi số) và ME-E1 cho các khóa trước K70. Chưa có: bản K70 của ME-E1, ME-NUT và "
         "ME-LUH (ảnh scan, cần OCR), TE1, TE2, TE-E2 (file không công khai).",
         extra=[admissions_section()])

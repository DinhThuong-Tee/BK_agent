"""Import Trường Vật liệu: the programme list of its undergraduate page and the curriculum frameworks
(fetch_smse_ctdt.py) with _ctdt_pdf. None of the frameworks states that it is the current one for 2026 (MS1 says
"from K65", TX1 "from K67", MS2/MS3/MS-E3 state no cohort), hence validity "chua_xac_nhan_hieu_luc".
"""

from pathlib import Path
import hashlib
import json
import re
import sys
import unicodedata

from bs4 import BeautifulSoup

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import main
from scripts.importers._vn_pdf import md_table

ROOT = Path(__file__).resolve().parents[2]
SID = "hd-ctdt-smse-2026"
LABEL = "Chương trình đào tạo Trường Vật liệu (smse.hust.edu.vn)"


def programme_list():
    folder = ROOT / "data/corpus_sources" / SID
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    raw = (folder / "files" / "dao-tao-dai-hoc.html").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["page"]["sha256"]
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    rows = []
    for a in soup.find_all("a", href=True):
        text = unicodedata.normalize("NFC", " ".join(a.get_text(" ").split()))
        match = re.fullmatch(r"(CHƯƠNG TRÌNH .+) - ((?:MS|TX)[0-9A-Z-]*)", text)
        if match and "dao-tao-dai-hoc/" in a["href"] and [match[2], match[1]] not in [r[:2] for r in rows]:
            rows.append([match[2], match[1], "https://smse.hust.edu.vn" + a["href"] if a["href"].startswith("/") else a["href"]])
    assert len(rows) == 6, rows
    return (f"## Trường Vật liệu: các chương trình đào tạo đại học và mã — {LABEL}\n\n"
            "Theo trang \"Đào tạo đại học\" của Trường Vật liệu, trường quản lý các chương trình sau:\n\n"
            + md_table(["Mã", "Chương trình (như trên trang)", "Trang chương trình"], rows)
            + "\n\nGhi chú biên tập: MS5 (Kỹ thuật In) chỉ có quyển tích hợp cử nhân–thạc sĩ 2022 và quyển kỹ sư, chưa nhập; "
              "khung chương trình TX1 đặt trên trang bktextile.hust.edu.vn (trang chương trình của Trường Vật liệu dẫn sang).")


if __name__ == "__main__":
    main(SID, LABEL,
         "Danh sách 6 chương trình trên trang đào tạo đại học của Trường Vật liệu; khung chương trình được trang chương trình "
         "dẫn tới: MS1 (áp dụng từ khóa K65), MS2, MS3 (không ghi khóa), MS-E3 (bản tiếng Anh, bắt đầu từ mục 3. Program "
         "Content, không ghi khóa), TX1 (từ K67). Chưa xác nhận đây là bản áp dụng cho khóa 2026.",
         validity="chua_xac_nhan_hieu_luc", extra=[programme_list()])

"""Import Khoa Khoa học và Công nghệ Giáo dục: its undergraduate programme list and the current curriculum files
(fetch_fed_ctdt.py) with _ctdt_pdf. The list page names the programmes but not their admission codes; the codes are
those of the 2026 admissions catalogue (hd-danh-muc-ctdt-2026) for the same programme names, as the table says.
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
SID = "hd-ctdt-fed-2026"
LABEL = "Chương trình đào tạo Khoa Khoa học và Công nghệ Giáo dục (fed.hust.edu.vn)"
CATALOGUE = {  # programme name on the list page -> (code, name in the 2026 admissions catalogue)
    "Chương trình Đào tạo Cử nhân Công nghệ Giáo dục": ("ED2", "Công nghệ Giáo dục"),
    "Chương trình Đào tạo Cử nhân Quản lý Giáo dục": ("ED3", "Quản lý Giáo dục"),
    "Chương trình đào tạo Tâm lý học Công nghiệp và Tổ chức": ("ED5", "Tâm lý học công nghiệp và tổ chức (mới)"),
}


def programme_list():
    folder = ROOT / "data/corpus_sources" / SID
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8"))
    raw = (folder / "files" / "dai-hoc.html").read_bytes()
    assert hashlib.sha256(raw).hexdigest() == meta["page"]["sha256"]
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    found = {}
    for a in soup.find_all("a", href=True):
        text = unicodedata.normalize("NFC", " ".join(a.get_text(" ").split()))
        if text in CATALOGUE and "/dao-tao/dai-hoc/" in a["href"]:
            found[text] = a["href"] if a["href"].startswith("http") else "https://fed.hust.edu.vn" + a["href"]
    assert set(found) == set(CATALOGUE), found
    rows = [[text, CATALOGUE[text][0], CATALOGUE[text][1], url] for text, url in found.items()]
    return (f"## Khoa Khoa học và Công nghệ Giáo dục: các chương trình đào tạo đại học và mã — {LABEL}\n\n"
            "Theo trang \"Đại học\" của Khoa Khoa học và Công nghệ Giáo dục, khoa quản lý các chương trình sau:\n\n"
            + md_table(["Chương trình (như trên trang)", "Mã xét tuyển", "Tên trong danh mục tuyển sinh 2026", "Trang chương trình"], rows)
            + "\n\nGhi chú biên tập: trang khoa không ghi mã xét tuyển; mã lấy từ danh mục tuyển sinh 2026 của Đại học "
              "(hd-danh-muc-ctdt-2026) theo tên chương trình.")


if __name__ == "__main__":
    main(SID, LABEL,
         "Danh sách chương trình của trang đào tạo đại học Khoa Khoa học và Công nghệ Giáo dục; khung chương trình ED2 "
         "(từ K70), ED3 (K70), danh mục học phần ED5 (từ K71), được trang chương trình dẫn tới.",
         extra=[programme_list()])

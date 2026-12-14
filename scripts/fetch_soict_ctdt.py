"""Download the current SoICT curriculum books found by the outside-source search of 2026-11-25 into
data/corpus_sources/hd-ctdt-soict-2026/files/ (PDFs gitignored), with meta.json and extracted.txt.

Each book is linked from its programme page on soict.hust.edu.vn. Only the curriculum part is imported
(`use_pages`: structure, course list and study plan, and the latest change-log pages); the course outlines that
fill the rest of each book are not.
IT-EP (Quyen_CTDT_CNTT_VietPhap-v9-20251230_UPDATE-LOG_k70.pdf) is left out: pdfplumber merges two courses into one
row in its course table ("31 | 29 | IT2000 | IT3420"), so the table cannot be read reliably.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_soict_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-soict-2026"
UP = "https://soict.hust.edu.vn/wp-content/uploads/"
PAGE = "https://soict.hust.edu.vn/"
BOOKS = [  # (programme, file name, url, programme page linking it, title, pages to import)
    ("IT1", "it1_k70.pdf", UP + "CTDT-CN.KHMT-K70-V2025.03.28.pdf",
     PAGE + "chuong-trinh-khoa-hoc-may-tinh-ma-tuyen-sinh-it1.html",
     "Chương trình cử nhân Khoa học máy tính K70, phiên bản 2025.03.28", [[9, 13], [56, 61]]),
    ("IT-E7", "it-e7_v4.4.pdf", UP + "Quyen_CTDT_CNTT_Global-ICT_v4.4_07Oct2026.pdf",
     PAGE + "chuong-trinh-ky-su-cong-nghe-thong-tin-toan-cau-global-ict.html",
     "Chương trình CNTT Global ICT, phiên bản 4.4 ngày 07/10/2026", [[10, 16], [56, 59]]),
    ("IT-E15", "it-e15_v11112025.pdf",
     UP + "07.-CNTT-Chuong-trinh-dao-tao-An-toan-Khong-gian-so-Cyber-Security_v11112025_Cu_Nhan.pdf",
     PAGE + "chuong-trinh-elitech-an-toan-khong-gian-so-cyber-security-it-e15.html",
     "Chương trình cử nhân An toàn không gian số, phiên bản 11/11/2025", [[6, 11], [48, 52]]),
]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    meta = {"url": BOOKS[0][3], "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "application/pdf", "files": {}}
    texts = []
    for code, name, url, linked, title, pages in BOOKS:
        response = session.get(url, timeout=180)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), name
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            count = len(pdf.pages)
            used = [p for a, b in pages for p in range(a, b + 1)]
            text = "\n\f\n".join(pdf.pages[n - 1].extract_text() or "" for n in used)
        texts.append(f"===== {code} {name} (trang {pages}) =====\n{text}")
        meta["files"][name] = {"programme": code, "url": url, "linked_from": linked, "title": title,
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": count,
                               "use_pages": pages}
        print(code, name, count, "pages")
        time.sleep(3)
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

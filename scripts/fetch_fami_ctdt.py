"""Download Khoa Toán - Tin (fami.hust.edu.vn) programme sources into data/corpus_sources/hd-ctdt-fami-2026/files/:

- the undergraduate programme list page (/dao-tao/dao-tao-dai-hoc/), which names the four programmes;
- the curriculum tables FAMI publishes as web pages (course code, name, credits, planned semester): MI1 and MI2
  "cho các khóa từ K70", MI-E22 "từ K71";
- the TROY-IT curriculum PDF (Troy University catalog 2023–2024) linked from its programme page.
The corpus already has FAMI's course syllabi (hd-de-cuong-hoc-phan-fami-2025); this adds the programme structure.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_fami_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-fami-2026"
PAGE = "https://fami.hust.edu.vn/dao-tao/dao-tao-dai-hoc/"
TABLES = "https://fami.hust.edu.vn/co-van-hoc-tap/danh-muc-hoc-phan/"
HTML = [  # (programme code, file name, url)
    ("MI1", "mi1_k70.html", TABLES + "ctdt-cu-nhan-toan-tin-cho-cac-khoa-tu-k70/"),
    ("MI2", "mi2_k70.html", TABLES + "ctdt-cu-nhan-he-thong-thong-tin-quan-ly-cho-cac-khoa-tu-k70/"),
    ("MI-E22", "mi-e22_k71.html", TABLES + "ctdt-cu-nhan-khoa-hoc-tinh-toan-cho-cac-he-thong-thong-minh-tu-k71/"),
]
PDFS = [("TROY-IT", "troy-it_2023-2024.pdf", "https://fami.hust.edu.vn/wp-content/uploads/BSCS-Curriculum-2023-2024-updated.pdf")]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    meta = {"url": PAGE, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html+application/pdf", "pages": {}, "files": {}}
    for code, name, url in [(None, "dao-tao-dai-hoc.html", PAGE)] + HTML:
        response = session.get(url, timeout=60)
        response.raise_for_status()
        (folder / "files" / name).write_bytes(response.content)
        meta["pages"][name] = {"programme": code, "url": url, "sha256": hashlib.sha256(response.content).hexdigest()}
        print(code, name, len(response.content))
        time.sleep(2)
    texts = []
    for code, name, url in PDFS:
        response = session.get(url, timeout=120)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), name
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        texts.append(f"===== {code} {name} =====\n" + "\n\f\n".join(pages))
        meta["files"][name] = {"programme": code, "url": url, "sha256": hashlib.sha256(response.content).hexdigest(),
                               "pages": len(pages)}
        print(code, name, len(pages), "pages")
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

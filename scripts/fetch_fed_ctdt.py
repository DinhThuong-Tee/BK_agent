"""Download Khoa Khoa học và Công nghệ Giáo dục (fed.hust.edu.vn) sources into
data/corpus_sources/hd-ctdt-fed-2026/files/: its undergraduate programme list page and the current curriculum files
linked from the programme pages: ED2 "Khung CTĐT ngành Công nghệ giáo dục (từ K70)" (Google Drive), ED3 "Khung CTĐT
Cử nhân Quản lý giáo dục K70" (fed upload), ED5 "Danh mục học phần và kế hoạch học tập" from K71 (Google Drive).
Older versions (K69 and earlier) are not taken.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_fed_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-fed-2026"
PAGE = "https://fed.hust.edu.vn/vi/dao-tao/dai-hoc/"
DRIVE = "https://drive.google.com/uc?export=download&id={}"
DOCUMENTS = [  # (programme code, file name, download url, url as linked)
    ("ED2", "ed2_khung_k70.pdf", DRIVE.format("19FG0zde9pKMYPOV4P_2YOgjxlhIaF9F8"),
     "https://drive.google.com/file/d/19FG0zde9pKMYPOV4P_2YOgjxlhIaF9F8/view"),
    ("ED3", "ed3_khung_k70.pdf", "https://fed.hust.edu.vn/uploads/feed/dao-tao/20251116_khung-ctdt-k70_qlgd.pdf", None),
    ("ED5", "ed5_k71.pdf", DRIVE.format("1u8imc8r0_XkqPDiuxdVS_MQpUGtm0sBg"),
     "https://drive.google.com/file/d/1u8imc8r0_XkqPDiuxdVS_MQpUGtm0sBg/view"),
]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    page = session.get(PAGE, timeout=60)
    page.raise_for_status()
    (folder / "files" / "dai-hoc.html").write_bytes(page.content)
    meta = {"url": PAGE, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html+application/pdf",
            "page": {"url": PAGE, "sha256": hashlib.sha256(page.content).hexdigest()}, "files": {}}
    texts = []
    for code, name, url, linked in DOCUMENTS:
        time.sleep(2)
        response = session.get(url, timeout=120)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), (name, response.content[:80])
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        texts.append(f"===== {code} {name} =====\n" + "\n\f\n".join(pages))
        meta["files"][name] = {"programme": code, "url": linked or url,
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": len(pages)}
        print(code, name, len(pages), "pages")
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

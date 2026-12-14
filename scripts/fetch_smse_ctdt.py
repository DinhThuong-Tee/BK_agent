"""Download Trường Vật liệu (smse.hust.edu.vn) sources into data/corpus_sources/hd-ctdt-smse-2026/files/:

- the undergraduate programme list page (/vi/dao-tao/dao-tao-dai-hoc/), which names the six programmes and codes;
- the curriculum frameworks linked from the programme pages: MS1 (smse upload, "áp dụng từ khóa K65"), MS2 and
  MS3 (Google Drive, no cohort stated), MS-E3 (Google Drive, English, starts at "3. PROGRAM CONTENT"), TX1
  (bktextile.hust.edu.vn, "từ K67").
Not taken: MS5 (only the 92-page 2022 integrated book and the engineer book; decision 2026-11-24). The site answers
HTTP 429 to fast requests, so requests are spaced 8 s apart.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_smse_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-smse-2026"
PAGE = "https://smse.hust.edu.vn/vi/dao-tao/dao-tao-dai-hoc/"
DRIVE = "https://drive.google.com/uc?export=download&id={}"
DOCUMENTS = [  # (programme code, file name, download url, url as linked from the programme page)
    ("MS1", "ms1_khung_k65.pdf",
     "https://smse.hust.edu.vn/uploads/smse/dao-tao/2023_07/mse-k65-khung-ct-cu-nhan-2023-10-19-upload-web.pdf", None),
    ("MS2", "ms2_khung.pdf", DRIVE.format("1iX4oCXHYmRlFdYl-iN20SCfYAKgDbe4T"),
     "https://drive.google.com/file/d/1iX4oCXHYmRlFdYl-iN20SCfYAKgDbe4T/view"),
    ("MS3", "ms3_khung.pdf", DRIVE.format("1xw0Yuah69a2qSOnn624DUIVnowpSEWhf"),
     "https://drive.google.com/file/d/1xw0Yuah69a2qSOnn624DUIVnowpSEWhf/view"),
    ("MS-E3", "ms-e3_program.pdf", DRIVE.format("1-iJ-Sx6ooYzIk5tMsNY9tJNF5zyhWyaM"),
     "https://drive.google.com/file/d/1-iJ-Sx6ooYzIk5tMsNY9tJNF5zyhWyaM/view"),
    ("TX1", "tx1_khung_k67.pdf",
     "https://bktextile.hust.edu.vn/documents/71926/0/Khung+CT%C4%90T/74967b23-496a-4b62-8de4-85e3e0f10801", None),
]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    page = session.get(PAGE, timeout=60)
    page.raise_for_status()
    (folder / "files" / "dao-tao-dai-hoc.html").write_bytes(page.content)
    meta = {"url": PAGE, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html+application/pdf",
            "page": {"url": PAGE, "sha256": hashlib.sha256(page.content).hexdigest()}, "files": {}}
    texts = []
    for code, name, url, linked in DOCUMENTS:
        time.sleep(8)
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

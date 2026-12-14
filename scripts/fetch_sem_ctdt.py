"""Download Trường Kinh tế (sem.hust.edu.vn) study plans into data/corpus_sources/hd-ctdt-sem-2026/files/:
the one-page "Kế hoạch học tập chuẩn" PDFs (Google Drive) linked from the programme pages, for EM1, EM3, EM5,
EM-E14 (K70) and EM-E17 (K71). Found by the outside-source search of 2026-11-25.

sem.hust.edu.vn answers scripts with HTTP 406, so the programme pages were read with a browser-like fetch during
the search (WebFetch) and only the Drive files are downloaded here; `linked_from` records each programme page.
Not taken: EM2 (the K69 plan is view-only on Drive, no K70 link), EM-E13 (no link for K68–K70).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_sem_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-sem-2026"
DRIVE = "https://drive.google.com/uc?export=download&id={}"
SEM = "https://sem.hust.edu.vn/"
PLANS = [  # (programme, file name, Drive id, programme page, cohort as the page labels it)
    ("EM1", "em1_k70.pdf", "1ztiwfk05AylnNrd-QqPUte4UFJft_QFg", SEM + "chuong-trinh-cu-nhan-quan-ly-nang-luong", "K70"),
    ("EM3", "em3_k70.pdf", "1TM3JONudz9zJsJYE62foFpmksI30m65R", SEM + "chuong-trinh-tich-hop-quan-tri-kinh-doanh", "K70"),
    ("EM5", "em5_k70.pdf", "1nUlTf2dfdmOpHFAOKPc_Lr81hilOAFY1", SEM + "chuong-trinh-cu-nhan-tai-chinh-ngan-hang", "từ K70"),
    ("EM-E14", "em-e14_k70.pdf", "1myFgQG-Dtoo8DCLyvlsxvk_PSh27K70r",
     SEM + "chuong-trinh-tien-tien-logistics-va-quan-ly-chuoi-cung-ung", "K70"),
    ("EM-E17", "em-e17_k71.pdf", "153LiRDYeuVPWSdmNiVnz8SQsXlt5c5lr", SEM + "chuong-trinh-tien-tien-ke-toan", "từ K71"),
]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    meta = {"url": PLANS[0][3], "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "application/pdf", "files": {}}
    texts = []
    for code, name, drive, page, cohort in PLANS:
        response = session.get(DRIVE.format(drive), timeout=120)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), (name, response.content[:80])
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            text = "\n\f\n".join(p.extract_text() or "" for p in pdf.pages)
            count = len(pdf.pages)
        texts.append(f"===== {code} {name} =====\n{text}")
        meta["files"][name] = {"programme": code, "url": f"https://drive.google.com/file/d/{drive}/view",
                               "linked_from": page, "cohort": cohort,
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": count}
        print(code, name, count, "page(s)")
        time.sleep(2)
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

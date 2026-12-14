"""Download Trường Cơ khí (sme.hust.edu.vn) sources into data/corpus_sources/hd-ctdt-sme-2026/files/:

- the 2026 admissions page "Ngành – chương trình tuyển sinh năm 2026" (khoa → programme → code → quota table);
- the current curriculum PDFs with a text layer: the K70 annexes of ME1, ME-GU, TE3, TE-EP;
- the 4-page programme descriptions of ME2 and HE1 (SharePoint files linked from their programme pages).
- (2026-11-25) ME-NUT "Từ K69 - K70" (draft decision with annex) and ME-E1 for the cohorts before K70, both with a
  text layer.
Not taken: the K70 files of ME-E1, ME-LUH, ME-NUT are scans without a text layer (OCR later); TE1, TE2, TE-E2 link
personal OneDrive/SharePoint files that need a login; other older versions.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_sme_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-sme-2026"
UP = "https://sme.hust.edu.vn/uploads/sme/dao-tao/"
SP = "https://husteduvn-my.sharepoint.com/:b:/g/personal/sme_hust_edu_vn/"
PAGE = "https://sme.hust.edu.vn/vi/tuyen-sinh/tuyen-sinh-dai-hoc/nganh-chuong-trinh-tuyen-sinh-nam-2025-30.html"
DOCUMENTS = [  # (programme code, file name, url)
    ("ME1", "me1_k70.pdf", UP + "2026_08/ctdt-chuan-ky-thuat-co-dien-tu_k70.pdf"),
    ("ME-GU", "me-gu_k70.pdf", UP + "2026_08/update-me-gu-programme-from-k70-onwards.pdf"),
    ("TE3", "te3_k70.pdf", UP + "2025_07/te3-2026-phu-luc-qd-10445-phe-duyet-ctdt-chuan-ky-thuat-hang-khong_k70.pdf"),
    ("TE-EP", "te-ep_k70.pdf", UP + "2025_07/teep-2026-phu-luc-qd-10396-phe-duyet-ctdt-co-khi-hang-khong-pfiev_k70.pdf"),
    ("ME2", "me2_mo_ta.pdf", SP + "EW1xJTGkSJpMjGxpaMl3A28BZtV6Bz35DUKngyBU6TIExA?e=DdNKtC&download=1"),
    ("HE1", "he1_mo_ta.pdf", SP + "ESiN4HKvW-9Emw8tv4oX3sIBf7iBIvjF7K763qAcOrg_uQ?e=Q3pE0T&download=1"),
    # Added 2026-11-25 (outside-source search): text versions linked from the programme pages.
    # ME-NUT: draft decision approving the updated programme "Từ K69 - K70" with its course-list annex.
    ("ME-NUT", "me-nut_k69-k70.pdf", UP + "2026_11/nut-k69.pdf"),
    # ME-E1: course list and study plan for the cohorts before K70 (the K70 file is a scan).
    ("ME-E1", "me-e1_truoc_k70.pdf", "https://drive.google.com/uc?export=download&id=1oKaGJ5xoW36uj6wDpc1FLZ6TyVkckwF-"),
]


TITLES = {  # file name -> title shown in the section headings, as the file states it
    "me-nut_k69-k70.pdf": "Quyết định (bản chưa ghi số, 2025) phê duyệt cập nhật CTĐT ME-NUT, áp dụng với các khóa từ K69",
    "me-e1_truoc_k70.pdf": "Danh mục học phần và kế hoạch học tập chuẩn ME-E1 (các khóa trước K70)",
}


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    page = session.get(PAGE, timeout=60)
    page.raise_for_status()
    (folder / "files" / "tuyen-sinh-2026.html").write_bytes(page.content)
    meta = {"url": PAGE, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html+application/pdf",
            "page": {"url": PAGE, "sha256": hashlib.sha256(page.content).hexdigest()}, "files": {}}
    texts = []
    for code, name, url in DOCUMENTS:
        response = session.get(url, timeout=120)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), (name, response.content[:80])
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            pages = [p.extract_text() or "" for p in pdf.pages]
        texts.append(f"===== {code} {name} =====\n" + "\n\f\n".join(pages))
        meta["files"][name] = {"programme": code, "url": url.replace("&download=1", ""), "title": TITLES.get(name),
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": len(pages)}
        print(code, name, len(pages), "pages")
        time.sleep(2)
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

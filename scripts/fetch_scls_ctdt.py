"""Download the current curriculum PDFs of Trường Hóa và Khoa học Sự sống (scls.hust.edu.vn) into
data/corpus_sources/hd-ctdt-scls-2026/files/.

Each file has a detail page (/vi/download/Chuong-trinh-dao-tao/<slug>.html); the file link only works in the same
session right after that page was opened, and the site answers HTTP 429 to fast requests, so requests are spaced
~10 s apart. Only the current (K70/K71) document of each programme is taken (CH1: the K71 decision, not the K70 integrated
bachelor–master book); older books and the agreements with
partner universities are not (coverage audit decision of 2026-11-24). Writes meta.json (detail page, file url,
sha256, pages, programme) and extracted.txt (pdfplumber text per file, for review).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_scls_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-scls-2026"
SITE = "https://scls.hust.edu.vn"
DETAIL = SITE + "/vi/download/Chuong-trinh-dao-tao/{}.html"
FILE = SITE + "/index.php?language=vi&nv=download&op=down&filename={}"
DOCUMENTS = [  # (programme code, programme page slug, detail slug, file name)
    ("CH1", "ky-thuat-hoa-hoc", "qd-ctdt-ky-thuat-hoa-hoc-k71-ct-chuan", "qd_ctdt_ky_thuat_hoa_hoc_k71_ct_chuan.pdf"),
    ("CH2", "hoa-hoc", "2026-scls-ch2-cu-nhan-hoa-hoc-k70", "2026_scls_ch2_cu_nhan_hoa_hoc_k70.pdf"),
    ("CH-E11", "ky-thuat-hoa-duoc-elitech", "qd-cap-nhat-cttt-hoa-duoc-k70", "qd_cap_nhat_cttt_hoa_duoc_k70.pdf"),
    ("CH-E20", "hoa-hoc-my-pham", "2026-scls-che20-hoa-hoc-my-pham-khung-ctdt", "2026_scls_che20_hoa_hoc_my_pham_khung_ctdt.pdf"),
    ("BF1", "ky-thuat-sinh-hoc", "ctdt-ky-thuat-sinh-hoc-k70-ctdt-chuan", "ctdt_ky_thuat_sinh_hoc_k70_ctdt_chuan.pdf"),
    ("BF2", "ky-thuat-thuc-pham", "2025-scls-bf2-cu-nhan-kttp-k70", "2025_scls_bf2_cu_nhan_kttp_k70.pdf"),
    ("BF-E12", "ky-thuat-thuc-pham-elitech", "2025-scls-bf-e12-cttt-kttp-khung-k70", "2025_scls_bf_e12_cttt_kttp_khung_k70.pdf"),
    ("BF-E19", "ky-thuat-sinh-hoc-elitech", "2025-scls-bf-e19-cttt-ktsh-khung-k70", "2025_scls_bf_e19_cttt_ktsh_khung_k70.pdf"),
    ("EV1", "ky-thuat-moi-truong", "2025-scls-ev1-ktmt-khung-k70", "2025_scls_ev1_ktmt_khung_k70.pdf"),
    ("EV2", "quan-ly-tai-nguyen-va-moi-truong", "ctdt-quan-ly-tai-nguyen-va-moi-truong-k70", "ctdt_quan_ly_tai_nguyen_va_moi_truong_k70.pdf"),
]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    meta = {"url": SITE + "/vi/download/Chuong-trinh-dao-tao/", "linked_from": None,
            "retrieved_on": datetime.date.today().isoformat(), "content_type": "application/pdf", "files": {}}
    texts = []
    for code, programme, slug, name in DOCUMENTS:
        session = requests.Session()
        session.headers["User-Agent"] = "Mozilla/5.0"
        session.get(DETAIL.format(slug), timeout=60).raise_for_status()
        time.sleep(10)
        response = session.get(FILE.format(name), timeout=120)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), (name, response.content[:80])
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            pages = [page.extract_text() or "" for page in pdf.pages]
        texts.append(f"===== {code} {name} =====\n" + "\n\f\n".join(pages))
        meta["files"][name] = {"programme": code, "programme_page": f"{SITE}/vi/dao-tao/{programme}/",
                               "detail": DETAIL.format(slug), "url": FILE.format(name),
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": len(pages)}
        print(code, name, len(pages), "pages")
        time.sleep(10)
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

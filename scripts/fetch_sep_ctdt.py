"""Download Khoa Vật lý Kỹ thuật (sep.hust.edu.vn) programme sources into data/corpus_sources/hd-ctdt-sep-2026/files/:

- the three undergraduate programme pages (PH1, PH2, PH3), which state the admission code and link "Khung CTĐT";
- the three curriculum pages they link to (cử nhân Vật lý kỹ thuật, Kỹ thuật hạt nhân, Vật lý Y khoa), published as
  HTML tables: an overview by knowledge block and a detailed course table with planned semesters.
The pages do not say which cohorts the detailed tables apply to (the PH1 page labels its overview "K69").

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_sep_ctdt.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-sep-2026"
BASE = "https://sep.hust.edu.vn/dao-tao/"
PAGES = [  # (programme code, kind, file name, url)
    ("PH1", "programme", "ph1.html", BASE + "he-dai-hoc/chuong-trinh-vat-ly-ky-thuat-ma-tuyen-sinh-ph1.html"),
    ("PH2", "programme", "ph2.html", BASE + "he-dai-hoc/chuong-trinh-dao-tao-ky-thuat-hat-nhan-ph2.html"),
    ("PH3", "programme", "ph3.html", BASE + "he-dai-hoc/chuong-trinh-dao-tao-dai-hoc-vat-ly-y-khoa-ph3.html"),
    ("PH1", "curriculum", "khung_ph1.html", BASE + "khung-ctdt/cu-nhan-vat-ly-ky-thuat.html"),
    ("PH2", "curriculum", "khung_ph2.html", BASE + "khung-ctdt/cu-nhan-ky-thuat-hat-nhan.html"),
    ("PH3", "curriculum", "khung_ph3.html", BASE + "khung-ctdt/cu-nhan-vat-ly-y-khoa.html"),
]


def extract(folder, meta):
    """extracted.txt: the article text of every page, for review and diffs."""
    texts = []
    for name, info in meta["pages"].items():
        soup = BeautifulSoup((folder / "files" / name).read_bytes().decode("utf-8"), "html.parser")
        texts.append(f"===== {info['programme']} {info['kind']} {info['url']} =====\n"
                     + soup.select_one(".entry-content").get_text("\n", strip=True))
    (folder / "extracted.txt").write_text("\n".join(texts) + "\n", encoding="utf-8")


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    meta = {"url": PAGES[0][3], "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "text/html", "pages": {}, "files": {}}
    for code, kind, name, url in PAGES:
        response = session.get(url, timeout=60)
        response.raise_for_status()
        (folder / "files" / name).write_bytes(response.content)
        meta["pages"][name] = {"programme": code, "kind": kind, "url": url,
                               "sha256": hashlib.sha256(response.content).hexdigest()}
        print(code, kind, name, len(response.content))
        time.sleep(3)
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    extract(folder, meta)


if __name__ == "__main__":
    main()

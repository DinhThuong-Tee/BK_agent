"""Download older curriculum versions that are still the only public text for their programme (outside-source search
of 2026-11-25) into data/corpus_sources/hd-ctdt-ban-cu-2026/files/:

- IT2 "Chương trình giáo dục đại học 2017" and IT-E6 "Chương trình giáo dục đại học 2020" (soict.hust.edu.vn books;
  only the course-list pages are imported, `use_pages`: their change logs run as one over-long paragraph);
- MS5 "Chương trình đào tạo tích hợp 2020" cử nhân - thạc sĩ Kỹ thuật In (smse.hust.edu.vn, file dated 03.03.2022,
  issued when the code was CH3; course-list pages only);
- FL2 (IPE) programme page on sofl.hust.edu.vn with its course table (political-theory codes of before 2021).
Each is labelled with its programme year: they may not be the version a current cohort follows.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_ctdt_ban_cu.py
"""

import datetime
import hashlib
import json
from pathlib import Path
import time

import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-ctdt-ban-cu-2026"
SOICT = "https://soict.hust.edu.vn/"
BOOKS = [  # (programme, file name, url, page linking it, title, pages to import)
    ("IT2", "it2_ctdt_2017.pdf", SOICT + "wp-content/uploads/Bachelor-Computer-Engineering-program.pdf",
     SOICT + "chuong-trinh-dao-tao-cong-nghe-thong-tin-ky-thuat-may-tinh-it2.html",
     "bản cũ: Chương trình giáo dục đại học 2017, cử nhân Kỹ thuật máy tính", [[8, 11]]),
    ("IT-E6", "it-e6_ctdt_2020.pdf", SOICT + "wp-content/uploads/Bachelor-Hedspi-program.pdf",
     SOICT + "chuong-trinh-ky-su-cong-nghe-thong-tin-viet-nam-nhat-ban-hedspi.html",
     "bản cũ: Chương trình giáo dục đại học 2020, CNTT Việt - Nhật", [[10, 16]]),
    ("MS5", "ms5_ctdt_2020.pdf",
     "https://smse.hust.edu.vn/uploads/smse/dao-tao/2023_07/ctdt-cu-nhan-thac-si-kh-kt-in_song-ngu.03.03.2022.pdf",
     "https://smse.hust.edu.vn/vi/dao-tao/dao-tao-dai-hoc/chuong-trinh-ky-thuat-in-6.html",
     "bản cũ: Chương trình đào tạo tích hợp cử nhân - thạc sĩ Kỹ thuật In 2020 (file 03.03.2022)", [[11, 18]]),
]
# MS5 is an integrated bachelor-master programme: its master's blocks (D, E, F, G) are postgraduate content (topic
# 33_sau_dai_hoc rule), so its course tables are read up to the first of them.
STOP = {"ms5_ctdt_2020.pdf": r"D\. Kiến thức ngành rộng"}
PAGES = [("FL2", "fl2.html", "https://sofl.hust.edu.vn/nganh-fl2")]


def main():
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    meta = {"url": BOOKS[0][3], "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "content_type": "application/pdf+text/html", "files": {}, "pages": {}}
    texts = []
    for code, name, url, linked, title, pages in BOOKS:
        response = session.get(url, timeout=180)
        response.raise_for_status()
        assert response.content.startswith(b"%PDF-"), name
        (folder / "files" / name).write_bytes(response.content)
        with pdfplumber.open(folder / "files" / name) as pdf:
            count = len(pdf.pages)
            text = "\n\f\n".join(pdf.pages[n - 1].extract_text() or "" for a, b in pages for n in range(a, b + 1))
        texts.append(f"===== {code} {name} (trang {pages}) =====\n{text}")
        meta["files"][name] = {"programme": code, "url": url, "linked_from": linked, "title": title,
                               "sha256": hashlib.sha256(response.content).hexdigest(), "pages": count, "use_pages": pages,
                               "stop_group": STOP.get(name)}
        print(code, name, count, "pages")
        time.sleep(3)
    for code, name, url in PAGES:
        response = session.get(url, timeout=60)
        response.raise_for_status()
        (folder / "files" / name).write_bytes(response.content)
        meta["pages"][name] = {"programme": code, "url": url, "sha256": hashlib.sha256(response.content).hexdigest()}
        print(code, name, len(response.content), "bytes")
    (folder / "extracted.txt").write_text("\n".join(texts), encoding="utf-8")
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

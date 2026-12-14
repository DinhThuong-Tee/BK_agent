"""Download FAMI (Khoa Toán - Tin) course syllabi linked from https://fami.hust.edu.vn/de-cuong-mon-hoc/.

The page lists one link per course variant (e.g. "MI1111. Giải tích 1 – Nhóm 1"). Most links are Google
Drive folders holding the syllabus PDF next to slides and exercise sheets; a few link a PDF directly.
For each folder the public listing (drive.google.com/embeddedfolderview) is read and the one PDF that is
not slides/exercises/sample exams is taken as the syllabus. Writes data/corpus_sources/<SID>/:
- files/<n>.pdf (gitignored) — one per course variant, in page order;
- meta.json — page url/sha256 and, per file, link text, Drive id, file name, Drive "last modified", sha256;
- extracted.txt — page-order concatenation of each PDF's text layer, each preceded by "===== FILE n: … =====".

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_fami_syllabi.py
"""

import datetime
import hashlib
import io
import json
from pathlib import Path
import re
import unicodedata

from bs4 import BeautifulSoup
import pdfplumber
import requests

ROOT = Path(__file__).resolve().parents[1]
SID = "hd-de-cuong-hoc-phan-fami-2025"
PAGE = "https://fami.hust.edu.vn/de-cuong-mon-hoc/"
NOT_SYLLABUS = re.compile(r"bài tập|bai ?tap|bttk|slide|minh ?h[oọ]a|exercise|đề thi", re.I)


def nfc(text):
    return unicodedata.normalize("NFC", text)


def folder_entries(session, folder_id):
    html = session.get("https://drive.google.com/embeddedfolderview", params={"id": folder_id}, timeout=60).text
    out = []
    for entry in BeautifulSoup(html, "html.parser").select(".flip-entry"):
        link, title = entry.find("a", href=True), entry.select_one(".flip-entry-title")
        modified = entry.select_one(".flip-entry-last-modified")
        out.append({"name": nfc(title.get_text().strip()) if title else "", "href": link["href"] if link else "",
                    "modified": modified.get_text().strip() if modified else ""})
    return out


def main():
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    page = session.get(PAGE, timeout=60)
    page.raise_for_status()
    folder = ROOT / "data/corpus_sources" / SID
    (folder / "files").mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(page.content)
    soup = BeautifulSoup(page.content.decode("utf-8"), "html.parser")
    items = []
    for li in soup.find_all("li"):
        link = li.find("a", href=True)
        text = nfc(" ".join(li.get_text(" ").split()))
        if link and re.match(r"MI\d{4}", text):
            items.append((text, link["href"]))
    files, chunks = [], []
    for n, (text, href) in enumerate(items, 1):
        record = {"n": n, "link_text": text, "link": href}
        folder_id = re.search(r"/folders/([\w-]+)", href)
        if folder_id:
            entries = folder_entries(session, folder_id.group(1))
            pdfs = [e for e in entries if "/file/d/" in e["href"] and e["name"].lower().endswith(".pdf")
                    and not NOT_SYLLABUS.search(e["name"])]
            assert len(pdfs) == 1, (text, entries)
            record.update(file_name=pdfs[0]["name"], drive_modified=pdfs[0]["modified"])
            href = pdfs[0]["href"]
        file_id = re.search(r"/file/d/([\w-]+)", href)
        if file_id:
            record["drive_id"] = file_id.group(1)
            response = session.get("https://drive.google.com/uc", params={"export": "download", "id": file_id.group(1)},
                                   timeout=180)
        else:
            record["file_url"] = href
            response = session.get(href, timeout=180)
        data = response.content
        if not data.startswith(b"%PDF-"):
            record["error"] = f"not a PDF (HTTP {response.status_code}, {len(data)} bytes)"
            files.append(record)
            print(f"{n:2} {text}: {record['error']}")
            continue
        (folder / "files" / f"{n:02}.pdf").write_bytes(data)
        with pdfplumber.open(io.BytesIO(data)) as pdf:
            text_layer = "\n".join(page_.extract_text() or "" for page_ in pdf.pages)
            record["pages"] = len(pdf.pages)
        record["sha256"] = hashlib.sha256(data).hexdigest()
        files.append(record)
        chunks.append(f"===== FILE {n:02}: {text} =====\n{nfc(text_layer).strip()}\n")
        print(f"{n:2} {text}: {record['pages']} pages")
    (folder / "extracted.txt").write_text("\n".join(chunks), encoding="utf-8")
    meta = {"url": PAGE, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(page.content).hexdigest(), "bytes": len(page.content), "content_type": "text/html",
            "files": files}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


if __name__ == "__main__":
    main()

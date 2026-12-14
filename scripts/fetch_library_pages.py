"""Download library.hust.edu.vn pages (Drupal nodes) into data/corpus_sources/<source_id>/.

Writes source.html (gitignored), meta.json and extracted.txt (the node body, ".field-name-body", with the
page title as the first line; links kept as "text (address)" as in scripts/fetch_ctt_pages.py). The pages
carry no posting date. Gaps found by the coverage audit (reports/corpus_gap_audit_2026-11-23.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_library_pages.py [source_id ...]
"""

import datetime
import hashlib
import json
from pathlib import Path
import sys

from bs4 import BeautifulSoup
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fetch_ctsv_handbook import block_text
from scripts.fetch_ctt_pages import extract, links

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://library.hust.edu.vn/vi/node/"
PAGES = {  # source_id: node number
    "hd-thu-vien-cau-hoi-thuong-gap-2026": 50,
    "hd-thu-vien-muon-ve-nha-2026": 38,
    "hd-thu-vien-phong-doc-tu-chon-2026": 57,
    "hd-thu-vien-phong-hoc-nhom-2026": 1362,
    "hd-thu-vien-muon-tai-cho-2026": 1300,
    "hd-thu-vien-gia-han-2026": 183,
    "hd-thu-vien-thanh-toan-ra-truong-2026": 61,
    "hd-thu-vien-tai-khoan-ban-doc-2026": 49,
    "hd-thu-vien-tai-nguyen-so-2026": 52,
    "hd-thu-vien-lien-he-2026": 48,
    "tb-thu-vien-hotline-2026": 1602,
    "tb-thu-vien-thay-doi-khong-gian-2026": 1604,
    "hd-thu-vien-gio-phuc-vu-2026": 425,
    "hd-thu-vien-noi-quy-2026": 402,
    "hd-thu-vien-chinh-sach-tai-nguyen-so-2026": 1079,
}
# Pages whose words are split across inline <span>s ("Đ", "ối", " với"): read block by block, so a paragraph's
# inline pieces join as the browser shows them (scripts/fetch_ctsv_handbook.block_text). Older pages keep extract().
BLOCK_PAGES = {"hd-thu-vien-gio-phuc-vu-2026", "hd-thu-vien-noi-quy-2026", "hd-thu-vien-chinh-sach-tai-nguyen-so-2026"}


def article(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    title = " ".join((soup.select_one("h1") or soup.title).get_text(" ").split())
    return title, soup.select_one(".field-name-body") or soup.select_one("#content .content")  # node 48 (Liên hệ) has no body field


def fetch(sid, number):
    url = BASE + str(number)
    response = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    raw = response.content
    title, box = article(raw.decode("utf-8"))
    assert box is not None, (sid, "no .field-name-body")
    folder = ROOT / "data/corpus_sources" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(raw)
    text = block_text(str(box)) if sid in BLOCK_PAGES else extract(box, url)
    (folder / "extracted.txt").write_text(title + "\n" + text, encoding="utf-8")
    meta = {"url": url, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "content_type": "text/html",
            "title": title, "posted_on": None, "links": [{"text": t, "href": h} for t, h in links(box, url)],
            "embedded_images": len(box.find_all("img"))}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sid}: node {number}, {len(raw)} bytes, {len(meta['links'])} links, {meta['embedded_images']} images")


def main():
    for sid in sys.argv[1:] or PAGES:
        fetch(sid, PAGES[sid])


if __name__ == "__main__":
    main()

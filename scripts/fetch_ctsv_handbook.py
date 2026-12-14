"""Download CTSV student-handbook articles (ctsv.hust.edu.vn/so-tay-sv/<id>/<slug>) into data/corpus_sources/<source_id>/.

The handbook is a JavaScript app; article bodies come from the HUST API
https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo (POST {"DocumentID": id}). Writes:
- source.html (gitignored): the API title + HTML body, rendered as a page;
- meta.json: page url, API, DocumentID, TimeCreate (the article's own creation time in the CMS), links;
- extracted.txt: block-aware text (inline tags kept on one line; <table> -> Markdown table).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_ctsv_handbook.py [source_id ...]
"""

import datetime
import hashlib
import html
import json
from pathlib import Path
import re
import sys
import unicodedata

from bs4 import BeautifulSoup, NavigableString
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._html_links import inline_links

ROOT = Path(__file__).resolve().parents[1]
API = "https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo"
PAGES = {  # source_id: DocumentID
    "hd-ktx-nha-tro-2026": 48,
    "hd-kham-benh-tram-y-te-2026": 50,
    "hd-bhyt-2026": 70,
    "hd-bhyt-k71-2026": 51,
    "hd-bao-hiem-than-the-k71-2026": 136,
    "hd-cap-giay-to-sv-2026": 63,
    "hd-the-gui-xe-xe-buyt-2026": 74,
    "hd-gui-xe-the-sv-2025": 131,
    "hd-tu-van-tam-ly-2026": 98,
    "hd-lien-he-don-vi-2026": 80,
    # Batch 2 (14/11/2026).
    "hd-thu-tuc-ban-dao-tao-2026": 69,
    "hd-thanh-toan-ra-truong-2026": 73,
    "hd-tra-ho-so-ra-truong-2026": 124,
    "hd-le-tot-nghiep-thang-9-2026": 135,
    "hd-di-chuyen-nvqs-2025": 47,
    "hd-hoc-ba-2026": 100,
    "hd-email-sinh-vien-2025": 57,
    "hd-lam-the-sv-2024": 106,
    "hd-canh-giac-lua-dao-2026": 128,
    # Batch 3 (14/11/2026).
    "hd-notebooklm-hoc-tap-2026": 127,
    "hd-tai-lieu-hoc-tap-2026": 67,
    "hd-tim-thuc-tap-viec-lam-2026": 138,
    "hd-ho-tro-sv-khuyet-tat-2026": 144,
    "hd-cong-thong-tin-sv-2026": 58,
    # Batch 4 (23/11/2026): gaps found by the coverage audit (reports/corpus_gap_audit_2026-11-23.md).
    "hd-thu-vien-tqb-2026": 64,
    "hd-tam-tru-tam-vang-2026": 46,
    "hd-tim-nha-tro-2026": 99,
    "hd-thu-tuc-thuong-gap-2026": 72,
    "hd-office365-email-2026": 65,
    "hd-onedrive-2026": 132,
    "hd-chuyen-sinh-hoat-doan-2026": 133,
    "hd-chuyen-sinh-hoat-dang-2026": 115,
    "hd-ban-can-su-lop-2026": 101,
    "tb-kham-suc-khoe-dau-khoa-2026": 146,
    "hd-ho-so-nhap-hoc-k71-2026": 40,
    "tb-lich-nop-ho-so-nhap-hoc-2026": 43,
    "hd-tuan-dinh-huong-k71-2026": 83,
    "hd-hoat-dong-dau-khoa-k71-2026": 118,
    "hd-sv-nuoc-ngoai-2026": 116,
}
BLOCK = {"p", "div", "li", "h1", "h2", "h3", "h4", "h5", "h6", "tr", "ul", "ol", "table", "blockquote"}


def slug(title):
    text = unicodedata.normalize("NFD", title.replace("đ", "d").replace("Đ", "D"))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return re.sub(r"[^a-z0-9]+", "-", text).strip("-")


def table_md(table):
    rows = []
    for tr in table.find_all("tr"):
        cells = [" ".join(td.get_text(" ").split()) for td in tr.find_all(["td", "th"])]
        if any(cells):
            rows.append(cells)
    width = max(len(r) for r in rows)
    rows = [r + [""] * (width - len(r)) for r in rows]
    out = ["| " + " | ".join(rows[0]) + " |", "|" + "---|" * width]
    out += ["| " + " | ".join(r) + " |" for r in rows[1:]]
    return "\n".join(out)


def block_text(body_html):
    soup = BeautifulSoup(body_html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    inline_links(soup)  # before tables, so links inside cells keep their address too
    for table in soup.find_all("table"):
        table.replace_with(NavigableString("\n\n@@TABLE@@" + table_md(table).replace("\n", "@@NL@@") + "@@TABLE@@\n\n"))
    for br in soup.find_all("br"):
        br.replace_with(NavigableString("\n"))
    for tag in soup.find_all(BLOCK):
        tag.insert_after(NavigableString("\n"))
        tag.insert_before(NavigableString("\n"))
    text = soup.get_text("")
    text = text.replace("@@NL@@", "\n").replace("@@TABLE@@", "")
    lines = [re.sub(r"[ \t\xa0]+", " ", line).strip() for line in text.splitlines()]
    return "\n".join(line for line in lines if line) + "\n"


def fetch(session, sid, doc_id):
    response = session.post(API, json={"DocumentID": doc_id}, timeout=60)
    response.raise_for_status()
    data = response.json()
    assert data["RespCode"] == 0 and data["WebTitleInfo"]["DocumentID"] == doc_id, sid
    info = data["WebTitleInfo"]
    url = f"https://ctsv.hust.edu.vn/so-tay-sv/{doc_id}/{slug(info['Title'])}"
    page = ("<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\">"
            f"<title>{html.escape(info['Title'])}</title></head><body>"
            f"<!-- Rendered from HUST API {API}, DocumentID={doc_id}, page={url}, TimeCreate={info.get('TimeCreate')} -->"
            f"<h1>{html.escape(info['Title'])}</h1>{info['Description']}</body></html>").encode("utf-8")
    folder = ROOT / "data/corpus_sources" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(page)
    (folder / "extracted.txt").write_text(info["Title"] + "\n" + block_text(info["Description"]), encoding="utf-8")
    soup = BeautifulSoup(info["Description"], "html.parser")
    meta = {"url": url, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(page).hexdigest(), "bytes": len(page), "content_type": "text/html",
            "api": API, "document_id": doc_id, "title": info["Title"], "time_create": info.get("TimeCreate"),
            "links": [{"text": " ".join(a.get_text(" ").split()), "href": a["href"]} for a in soup.find_all("a", href=True)],
            "embedded_images": len(soup.find_all("img"))}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sid}: DocumentID {doc_id}, {info.get('TimeCreate')}, {len(page)} bytes")


def reextract(sid):
    """Rebuild extracted.txt from the saved source.html (no network)."""
    folder = ROOT / "data/corpus_sources" / sid
    page = (folder / "source.html").read_text(encoding="utf-8")
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    body = page.split("</h1>", 1)[1].rsplit("</body></html>", 1)[0]
    (folder / "extracted.txt").write_text(meta["title"] + "\n" + block_text(body), encoding="utf-8")
    print(f"{sid}: re-extracted")


def main():
    if sys.argv[1:2] == ["--reextract"]:
        for sid in sys.argv[2:] or PAGES:
            if (ROOT / "data/corpus_sources" / sid / "source.html").exists():
                reextract(sid)
        return
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0"
    for sid in sys.argv[1:] or PAGES:
        fetch(session, sid, PAGES[sid])


if __name__ == "__main__":
    main()

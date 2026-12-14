"""Download hust.edu.vn article pages into data/corpus_sources/<source_id>/.

Writes source.html (gitignored), meta.json (url, title, published/modified time from the page's
article:published_time / article:modified_time meta tags) and extracted.txt (the title, then the
"#news-bodyhtml" body as block-aware text with tables as Markdown, as in scripts/fetch_ctsv_handbook.py).
Gaps found by the coverage audit (reports/corpus_gap_audit_2026-11-23.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_hust_pages.py [source_id ...]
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

ROOT = Path(__file__).resolve().parents[1]
PAGES = {  # source_id: page url (not imported: the NCKH conference page, only links to 2022–2023 items)
    "tb-tuyen-sinh-thac-si-2026": "https://hust.edu.vn/vi/tuyen-sinh/cao-hoc/thong-bao-tuyen-sinh-trinh-do-thac-si-nam-2023-651873.html",
    "hd-cau-lac-bo-sinh-vien-2026": "https://hust.edu.vn/vi/sinh-vien/hoat-dong-cua-sinh-vien/cau-lac-bo-sinh-vien-654597.html",
    # Found by the outside-source search of 2026-11-25 (scratchpad outside_C/D.json); all on hust.edu.vn subdomains.
    "hd-phong-ban-trung-tam-2026": "https://hust.edu.vn/vi/co-cau-to-chuc-bai-viet/phong-ban-trung-tam-50716.html",
    "hd-hoc-bong-tong-hop-2025": "https://hust.edu.vn/vi/sinh-vien/hoc-bong-hoc-phi/hoc-bong-645445.html",
    "hd-trung-tam-y-te-2021": "https://hust.edu.vn/en/campus-life/campus-life/medical-services-128660.html",
    "hd-ho-tro-viec-lam-2021": "https://hust.edu.vn/en/campus-life/campus-life/career-services-553661.html",
    "hd-ky-tuc-xa-gioi-thieu-2021": "https://hust.edu.vn/en/campus-life/facilities/dormitory-553635.html",
}


def meta_time(soup, prop):
    tag = soup.find("meta", property=prop)
    if tag and tag.get("content"):
        return tag["content"][:10]
    # "page" articles (e.g. the office directory) carry schema.org dates instead of article:* meta tags
    item = soup.find(attrs={"itemprop": {"article:published_time": "datePublished",
                                          "article:modified_time": "dateModified"}[prop]})
    return item.get_text(strip=True)[:10] if item else None


def fetch(sid, url):
    response = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    raw = response.content
    soup = BeautifulSoup(raw.decode("utf-8"), "html.parser")
    title = " ".join(soup.select_one("h1").get_text(" ").split())
    body = soup.select_one("#news-bodyhtml") or soup.select_one("#page-bodyhtml")
    assert body is not None, (sid, "no #news-bodyhtml / #page-bodyhtml")
    folder = ROOT / "data/corpus_sources" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(raw)
    (folder / "extracted.txt").write_text(title + "\n" + block_text(str(body)), encoding="utf-8")
    meta = {"url": url, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "content_type": "text/html",
            "title": title, "published_on": meta_time(soup, "article:published_time"),
            "modified_on": meta_time(soup, "article:modified_time"),
            "links": [{"text": " ".join(a.get_text(" ").split()), "href": requests.compat.urljoin(url, a["href"])}
                      for a in body.find_all("a", href=True)],
            "embedded_images": len(body.find_all("img"))}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sid}: {meta['published_on']} (sửa {meta['modified_on']}), {len(raw)} bytes, "
          f"{len(meta['links'])} links, {meta['embedded_images']} images")


def main():
    for sid in sys.argv[1:] or PAGES:
        fetch(sid, PAGES[sid])


if __name__ == "__main__":
    main()

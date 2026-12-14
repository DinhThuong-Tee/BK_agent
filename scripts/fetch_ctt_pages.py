"""Download ctt.hust.edu.vn article pages (DisplayBaiViet) into data/corpus_sources/<source_id>/.

Writes source.html (gitignored), meta.json and extracted.txt (article text from the
".col-md-9" column; ".content1" is an empty element on these pages). Embedded base64
images are saved to pages/image-N.<ext> (gitignored) for transcription by hand.
Existing folders are refreshed; a changed page shows up as a new sha256 in meta.json.

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_ctt_pages.py [source_id ...]
"""

import base64
import datetime
import hashlib
import json
from pathlib import Path
import re
import sys
from urllib.parse import urljoin

from bs4 import BeautifulSoup
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts._html_links import inline_links

ROOT = Path(__file__).resolve().parents[1]
BASE = "https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet="
PAGES = {  # source_id: bài viết number
    "hd-luu-y-dang-ky-datn-bv38038-2026": 38038,
    "hd-kiem-tra-dieu-kien-tn-bv3179-2026": 3179,
    "hd-dinh-chinh-diem-thi-bv44-2026": 44,
    "hd-ban-sao-bang-tn-bv43-2026": 43,
    "hd-nhan-bang-tn-bv42-2026": 42,
    "hd-nhan-bang-mat-bang-bv35517-2026": 35517,
    "hd-nhan-bang-mat-bang-bv35518-2026": 35518,
    "hd-bieu-mau-nghi-hoc-bv96-2026": 96,
    "hd-bieu-mau-hoc-tap-bv77-2026": 77,
    "hd-bieu-mau-datn-tn-bv95-2026": 95,
    # P2 batch (14/11/2026).
    "tb-deo-the-sv-bv40325-2026": 40325,
    "tb-khung-gio-len-lop-bv33321-2026": 33321,
    # Inventory batch (14/11/2026).
    "hd-chuyen-truong-du-hoc-sinh-bv35798-2026": 35798,
    "tb-tra-cuu-diem-ky-moi-nhat-bv34476-2026": 34476,
    "hd-thu-bao-ctt-dao-tao-bv16149-2026": 16149,
    "tb-hoc-bong-tdn-20261-bv51636-2026": 51636,
}


def article(html):
    soup = BeautifulSoup(html, "html.parser")
    for tag in soup(["script", "style"]):
        tag.decompose()
    return soup.select_one(".col-md-9")


def extract(box, url=None):
    """Article text; web links are kept as "text (address)" (see scripts/_html_links.py)."""
    box = BeautifulSoup(str(box), "html.parser")  # a copy: links() still reads the original anchors
    inline_links(box, url)
    text = re.sub(r"[ \t\xa0]+", " ", box.get_text("\n"))
    return re.sub(r"\n\s*\n+", "\n", text).strip() + "\n"


def links(box, url):
    """(link text, absolute href) for every link inside the article."""
    out = []
    for a in box.find_all("a"):
        href = a.get("href")
        if href:
            out.append((" ".join(a.get_text(" ").split()), urljoin(url, href)))
    return out


def fetch(sid, number):
    url = BASE + str(number)
    response = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    raw = response.content
    folder = ROOT / "data/corpus_sources" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(raw)
    box = article(raw.decode("utf-8"))
    (folder / "extracted.txt").write_text(extract(box, url), encoding="utf-8")
    images = re.findall(r"data:image/(png|jpe?g);base64,([A-Za-z0-9+/=]+)", raw.decode("utf-8"))
    for index, (ext, data) in enumerate(images, 1):
        (folder / "pages").mkdir(exist_ok=True)
        (folder / "pages" / f"image-{index}.{ext}").write_bytes(base64.b64decode(data))
    meta = {"url": url, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "content_type": "text/html",
            "posted_on": None, "links": [{"text": t, "href": h} for t, h in links(box, url)],
            "embedded_images": len(images)}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sid}: {len(raw)} bytes, {len(meta['links'])} links, {len(images)} images")


def reextract(sid):
    """Rebuild extracted.txt from the saved source.html (no network)."""
    folder = ROOT / "data/corpus_sources" / sid
    box = article((folder / "source.html").read_bytes().decode("utf-8"))
    (folder / "extracted.txt").write_text(extract(box, BASE + str(PAGES[sid])), encoding="utf-8")
    print(f"{sid}: re-extracted")


def main():
    if sys.argv[1:2] == ["--reextract"]:
        for sid in sys.argv[2:] or PAGES:
            if (ROOT / "data/corpus_sources" / sid / "source.html").exists():
                reextract(sid)
        return
    for sid in sys.argv[1:] or PAGES:
        fetch(sid, PAGES[sid])


if __name__ == "__main__":
    main()

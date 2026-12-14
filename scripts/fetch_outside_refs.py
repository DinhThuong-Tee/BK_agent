"""Download owner-approved outside references (2026-11-25: news, government and bank pages outside *.hust.edu.vn)
into data/corpus_sources/<tk-source_id>/: source.html (gitignored), meta.json and extracted.txt (the article's
paragraphs, block by block). They are imported as reference only (verification "nguon_ngoai", see
scripts/corpus_builder_v4.py), each with its publisher and publication date.

Found by the outside-source search (scratchpad outside_C/D.json) for gaps of the coverage audit
(reports/corpus_gap_audit_2026-11-25.md).

    .venv\\Scripts\\python.exe -X utf8 scripts/fetch_outside_refs.py [source_id ...]
"""

import datetime
import hashlib
import json
from pathlib import Path
import sys
import time

from bs4 import BeautifulSoup
import requests

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from scripts.fetch_ctsv_handbook import block_text

ROOT = Path(__file__).resolve().parents[1]
# source_id: (url, publisher, published_on as the page states it, CSS selector of the article body)
PAGES = {
    "tk-vay-von-hssv-qd50-2026": (
        "https://www.vietnamplus.vn/tu-nam-2027-hoc-sinh-sinh-vien-kho-khan-duoc-vay-toi-da-8-trieu-dongthang-post1146513.vnp",
        "VietnamPlus (TTXVN)", "2026-11-06", ".article__body"),
    "tk-lai-suat-vay-hssv-2025": (
        "https://thanhtra.com.vn/tai-chinh-701717FFD/ngan-hang-chinh-sach-xa-hoi-giam-lai-suat-cho-vay-nhieu-chuong-trinh-tin-dung-chinh-sach-fd59f70d4.html",
        "Báo Thanh tra", "2025-12-06", "#editor-detail"),
    "tk-vay-von-stem-2025": (
        "https://daibieunhandan.vn/ngan-hang-chinh-sach-xa-hoi-ho-tro-sinh-vien-nganh-stem-tren-hanh-trinh-moi-10386376.html",
        "Báo Đại biểu Nhân dân", "2025-09-11", "article"),
    "tk-tam-hoan-nvqs-sinh-vien-2026": (
        "https://cafef.vn/chua-tot-nghiep-dai-hoc-co-duoc-tiep-tuc-tam-hoan-goi-nhap-ngu-188261114184141252.chn",
        "CafeF", "2026-11-14", "article"),
    "tk-ai-thong-tu-49-2026": (
        "https://baogialai.com.vn/tu-15-8-sinh-vien-dung-chatgpt-lam-bai-the-nao-de-khong-vi-pham-post595195.html",
        "Báo Gia Lai", "2026-08-15", ".article__sapo, .article__body"),
    "tk-chi-phi-an-o-gdqp-2024": (
        "https://daibieunhandan.vn/dai-hoc-bach-khoa-ha-noi-xin-loi-sau-vu-sinh-vien-phai-an-com-canh-thua-co-di-vat-post392581.html",
        "Báo Đại biểu Nhân dân", "2024-10-07", "article"),
    "tk-gia-ktx-2024": (
        "https://nguoiquansat.vn/ktx-tro-thanh-cuu-canh-cho-sinh-vien-khi-gia-nha-tro-tang-phi-ma-gap-10-lan-gia-ktx-175249.html",
        "Báo Người Quan Sát", "2024-11-06", "article"),
    "tk-tro-cap-xa-hoi-vbhn05-2021": (
        "https://caselaw.vn/van-ban-phap-luat/401957-van-ban-hop-nhat-so-05-vbhn-bgddt-ngay-30-08-2021-cua-bo-truong-bo-giao-duc-va-dao-tao-hop-nhat-quyet-dinh-ve-hoc-bong-va-tro-cap-xa-hoi-doi-voi-hoc-sinh-sinh-vien-cac-truong-dao-tao-cong-lap",
        "caselaw.vn (Văn bản hợp nhất 05/VBHN-BGDĐT của Bộ GD&ĐT)", "2021-08-30", "body"),
}


def body_of(soup, selector):
    for tag in soup(["script", "style", "noscript", "iframe", "form", "nav", "header", "footer", "aside", "figure"]):
        tag.decompose()
    candidates = soup.select(selector) or [soup.body]
    if "," in selector:  # several blocks (lead + body), joined in page order
        return BeautifulSoup("".join(str(node) for node in candidates), "html.parser")
    return max(candidates, key=lambda node: len(node.get_text(" ", strip=True)))


def fetch(sid):
    url, publisher, published, selector = PAGES[sid]
    response = requests.get(url, timeout=60, headers={"User-Agent": "Mozilla/5.0"})
    response.raise_for_status()
    raw = response.content
    soup = BeautifulSoup(raw.decode(response.encoding or "utf-8", errors="replace"), "html.parser")
    title = " ".join((soup.find("h1") or soup.title).get_text(" ").split())
    folder = ROOT / "data/corpus_sources" / sid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "source.html").write_bytes(raw)
    (folder / "extracted.txt").write_text(title + "\n" + block_text(str(body_of(soup, selector))), encoding="utf-8")
    meta = {"url": url, "linked_from": None, "retrieved_on": datetime.date.today().isoformat(),
            "sha256": hashlib.sha256(raw).hexdigest(), "bytes": len(raw), "content_type": "text/html",
            "title": title, "publisher": publisher, "published_on": published}
    (folder / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{sid}: {len(raw)} bytes, {title[:80]}")


def main():
    for sid in sys.argv[1:] or PAGES:
        fetch(sid)
        time.sleep(2)


if __name__ == "__main__":
    main()

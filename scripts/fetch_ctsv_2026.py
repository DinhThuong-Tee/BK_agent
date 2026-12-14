"""Fetch three PDFs linked directly by the HUST student-affairs handbook."""

from datetime import date
import hashlib
import html
import json
from pathlib import Path

import pdfplumber
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
API = "https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo"
# qd10370-2026: the published PDF leaves the number blank; 10370/QĐ-ĐHBK ngày 23/8/2026
# is cited in the preamble of both other signed documents below (see its meta.json).
SOURCES = [
    ("qd10370-2026", 141, "1wtSTDkVI5m_zaWTIWnv32FF521859gZu"),
    ("hd-khung-ky-luat-2026", 141, "1AoQBJmOPzb47O6tVG-JFVYlCkdOtdC1u"),
    ("hd-ren-luyen-2026", 96, "1WerKESynsFT2xEDXaMv4XvXI1EdylzAi"),
]


def main():
    session = requests.Session()
    for source_id, article_id, drive_id in SOURCES:
        linked_from = ("https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026"
                       if article_id == 141 else
                       "https://ctsv.hust.edu.vn/so-tay-sv/96/huong-dan-to-chuc-danh-gia-ket-qua-ren-luyen")
        article = session.post(API, json={"DocumentID": article_id}, timeout=30).json()
        assert article["RespCode"] == 0 and article["WebTitleInfo"]["DocumentID"] == article_id
        info = article["WebTitleInfo"]
        description = info["Description"]
        links = [a.get("href") for a in BeautifulSoup(description, "html.parser").find_all("a", href=True)]
        source_url = f"https://drive.google.com/file/d/{drive_id}/view"
        assert any(f"/file/d/{drive_id}/" in link for link in links), source_id
        directory = ROOT / "data/corpus_sources" / source_id
        directory.mkdir(parents=True, exist_ok=True)
        rendered = ("<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\">"
                    f"<title>{html.escape(info['Title'])}</title></head><body>"
                    f"<!-- Rendered from HUST API {API}, DocumentID={article_id}, page={linked_from} -->"
                    f"<h1>{html.escape(info['Title'])}</h1>{description}</body></html>")
        (directory / "linked_from.html").write_text(rendered, encoding="utf-8")
        response = session.get("https://drive.google.com/uc", params={"export": "download", "id": drive_id}, timeout=120)
        response.raise_for_status()
        if not response.content.startswith(b"%PDF-"):
            raise RuntimeError(f"{source_id}: Drive returned non-PDF content")
        pdf_path = directory / "source.pdf"
        pdf_path.write_bytes(response.content)
        with pdfplumber.open(pdf_path) as pdf:
            pages = len(pdf.pages)
            page_texts = [page.extract_text() or "" for page in pdf.pages]
            marks = []
            for annot in pdf.pages[0].annots:
                if getattr(annot["data"].get("FT"), "name", None) == "Sig":
                    value = annot["data"].get("V") or {}
                    raw = value.get("M")
                    if raw:
                        marks.append(raw.decode("ascii", errors="replace") if isinstance(raw, bytes) else str(raw))
        (directory / "extracted.txt").write_text("\n\n".join(f"===== PDF page {n} =====\n{text}" for n, text in enumerate(page_texts, 1)), encoding="utf-8")
        metadata = {
            "url": source_url,
            "linked_from": linked_from,
            "linked_from_api": API,
            "retrieved_on": date.today().isoformat(),
            "sha256": hashlib.sha256(response.content).hexdigest(),
            "bytes": len(response.content),
            "pages": pages,
            "pdf_kind": "text" if all(len(text.strip()) > 100 for text in page_texts) else "mixed_or_scan",
            "decision_number_note": "Trang đầu PDF công bố để trống số QĐ; source_id không dùng số suy ra từ văn bản khác.",
            "signature_m_page_1": marks,
        }
        meta_path = directory / "meta.json"
        if meta_path.exists():
            # Keep curated provenance fields (decision number, supersedes) across refetches.
            previous = json.loads(meta_path.read_text(encoding="utf-8"))
            for key in ("decision_number", "issued_on", "decision_number_note", "supersedes"):
                if key in previous:
                    metadata[key] = previous[key]
        meta_path.write_text(json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        print(f"{source_id}: {pages} pages, {len(response.content)} bytes, sha256={metadata['sha256']}, first-page signatures={len(marks)}")


if __name__ == "__main__":
    main()

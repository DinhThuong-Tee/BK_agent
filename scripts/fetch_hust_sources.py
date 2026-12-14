"""Download official HUST source documents into data/corpus_sources/<source_id>/.

Every source is either hosted on *.hust.edu.vn or linked directly from a
*.hust.edu.vn page (`linked_from`); for the latter the linking page is fetched
too and the link is asserted to be present on it. Writes source.pdf, meta.json
and extracted.txt (pdfplumber text per page). Curated fields already present in
meta.json (decision number, dates, notes) are preserved on refetch.

Usage: python -X utf8 scripts/fetch_hust_sources.py [source_id ...]
"""

from datetime import date
import hashlib
import html
import json
from pathlib import Path
import sys

import pdfplumber
import requests
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[1]
CTSV_API = "https://ctsv.hust.edu.vn/api-t/HWAdmin/GetWebTitleInfo"
CTSV_68 = "https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung"
CTT = "https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet="
UP = "https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_QDQC/Hoctap/"
# First line of an extracted.txt written by scripts/ocr_pages.py (raw Tesseract text); a refetch keeps it.
OCR_RAW = "# OCR thô"

# source_id: (download url, page that links it, CTSV handbook DocumentID or None, link marker on that page)
SOURCES = {
    # Form linked from row 38 of the Ban Đào tạo procedure table (handbook article 69).
    "hd-mau-don-ban-sao-van-bang-2026": (
        "https://ctt-sis.hust.edu.vn/Content/BieuMau/DonXinCapBangSaoBangTNBD.docx",
        "https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi",
        69, "DonXinCapBangSaoBangTNBD.docx"),
    "qd4600-2023": (UP + "QCDT-2023-upload.pdf", CTSV_68, 68, "QCDT-2023-upload.pdf"),
    "hd-mien-giam-hoc-phi-2025": ("drive:1NZx3Vbr632AyoRY-989ZKaFzabWprBrd", CTSV_68, 68,
                                  "1NZx3Vbr632AyoRY-989ZKaFzabWprBrd"),
    "hd-hoc-bong-kkht-2023": (
        "https://husteduvn-my.sharepoint.com/:b:/g/personal/khai_tranquang_hust_edu_vn1/"
        "ESCBPVQlzNFOlglsvRwxAZYBqxdZc6QR_f9Y2TuGC2IiSA?e=Pszv9k", CTSV_68, 68,
        "ESCBPVQlzNFOlglsvRwxAZYBqxdZc6QR_f9Y2TuGC2IiSA"),
    "hd-ngoaingu-k68-2024": (UP + "QD_ngoai_ngu_tu_K68_CQ_final.pdf", CTT + "43411", None,
                             "QD_ngoai_ngu_tu_K68_CQ_final.pdf"),
    "qd119-2021": (UP + "QD%20NN%20DHCQ-2020-2021-1501.pdf", CTT + "38018", None,
                             "QD%20NN%20DHCQ-2020-2021-1501.pdf"),
    "hd-hoc-bong-tdn-2026": ("drive:1-8jXP7H6J4Rgya4MDknTEynVIr1Oar-A", CTSV_68, 68,
                             "1-8jXP7H6J4Rgya4MDknTEynVIr1Oar-A"),
    "hd-luu-hoc-sinh-2025": ("drive:1kbAR6K4iKNMyOp0LKF9d7sOEI8FqF3im", CTSV_68, 68,
                             "1kbAR6K4iKNMyOp0LKF9d7sOEI8FqF3im"),
    "hd-cong-nhan-hp-kscs-2025": (
        "https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_KSCS/"
        "02_%20H%C6%B0%E1%BB%9Bng%20d%E1%BA%ABn%20c%C3%B4ng%20nh%E1%BA%ADn%20h%E1%BB%8Dc%20ph%E1%BA%A7n%20"
        "v%C3%A0o%20CT%C4%90T%20KSCS.pdf", CTT + "44490", None, "DTDH_KSCS/02_"),
    # Scanned PDFs (OCR, proofread against page images; see each verify.md).
    "qd1933-2021": (UP + "QD%20ban%20hanh%20QD%20chuyen%20doi%20hoc%20phan%20tuong%20duong.pdf", CTT + "38101", None,
                    "QD%20ban%20hanh%20QD%20chuyen%20doi%20hoc%20phan%20tuong%20duong.pdf"),
    "qd1791-2021": (UP + "QD%20ban%20hanh%20QD%20to%20chuc%20thi%20Truc%20tuyen.pdf", CTT + "38102", None,
                    "QD%20ban%20hanh%20QD%20to%20chuc%20thi%20Truc%20tuyen.pdf"),
    "qd1515-2021": (UP + "QD%20ban%20hanh%20QD%20to%20chuc%20day%20hoc%20tren%20nen%20tang%20CN%20ket%20noi%20-%20truc%20tuyen.pdf",
                    CTT + "38103", None, "QD%20ban%20hanh%20QD%20to%20chuc%20day%20hoc%20tren%20nen%20tang"),
    "qd5980-2023": (UP + "QD5980DT2023.pdf", CTT + "43399", None, "QD5980DT2023.pdf"),
    "qd6100-2023": (UP + "QD6100DT2023.pdf", CTT + "43400", None, "QD6100DT2023.pdf"),
    "qd7323-2023": (UP + "QD7323DT2023.pdf", CTT + "43401", None, "QD7323DT2023.pdf"),
    # National joint circular on GDQP&AN (miễn, tạm hoãn, đánh giá), hosted on ctt.hust.edu.vn and linked
    # from the CTSV handbook section "Quy định miễn học GDQP-AN".
    "hd-ttlt18-gdqp-an-2015": (UP + "01_1%202015%20TT%20Lien%20tich_QD%20danh%20gia%20QP-AN.pdf", CTSV_68, 68,
                               "01_1%202015%20TT%20Lien%20tich"),
    # P2 batch (14/11/2026).
    "hd-hoc-kscs-180tc-bv41372-2026": (UP + "01_3%20HD%20hoc%20chuyen%20tiep%20ky%20su%20180%20TC_Final.pdf",
                                       CTT + "41372", None, "01_3%20HD%20hoc%20chuyen%20tiep"),
    "qd5743-2022": (UP + "2022-12-21%20Quy%20dinh%20tuong%20duong%20NN.pdf", CTT + "40291", None,
                    "2022-12-21%20Quy%20dinh%20tuong%20duong%20NN.pdf"),
    "qd6126-2023": ("https://husteduvn-my.sharepoint.com/:b:/g/personal/khai_tranquang_hust_edu_vn1/"
                    "EQqI98V8izpJp6dbburn-hoB4VMhGi0TCzbqeA2KPVraXA?e=sB7rou", CTSV_68, 68,
                    "EQqI98V8izpJp6dbburn-hoB4VMhGi0TCzbqeA2KPVraXA"),
    # Batch 3 (14/11/2026): files linked from CTSV handbook articles 107, 129, 139.
    "hd-quy-dinh-clb-2023": ("drive:1XjlCGBOtz1Vr9-pSbLPYDDdbE9kT0j-U",
                             "https://ctsv.hust.edu.vn/so-tay-sv/107/huong-dan-trien-khai-cac-van-de-lien-quan-den-clb-sinh-vien",
                             107, "1XjlCGBOtz1Vr9-pSbLPYDDdbE9kT0j-U"),
    "tb-xet-tuyen-tai-nang-k71-2026": (
        "https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_Kehoach/2026-2027/"
        "ThongBao_TaiNang_K71_15082026.pdf",
        "https://ctsv.hust.edu.vn/so-tay-sv/139/thong-bao-ve-xet-tuyen-chuong-trinh-dao-tao-tai-nang", 139,
        "ThongBao_TaiNang_K71_15082026.pdf"),
    "hd-xet-tuyen-tai-nang-k71-2026": (
        "https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_Kehoach/2026-2027/"
        "QuyDinh_XetTuyen_TaiNang_K71_15082026_SV.pdf",
        "https://ctsv.hust.edu.vn/so-tay-sv/139/thong-bao-ve-xet-tuyen-chuong-trinh-dao-tao-tai-nang", 139,
        "QuyDinh_XetTuyen_TaiNang_K71_15082026_SV.pdf"),
    "hd-quy-dinh-thi-ta-dau-vao-k71-2026": (
        "https://clc.hust.edu.vn/xmedia/2026/08/QD-doi-voi-thi-sinh-thi-TA-dau-vao-K71.pdf",
        "https://ctsv.hust.edu.vn/so-tay-sv/129/ke-hoach-to-chuc-kiem-tra-danh-gia-nang-luc-tieng-anh-dau-vao-cua-sinh-vien-k71",
        129, "QD-doi-voi-thi-sinh-thi-TA-dau-vao-K71.pdf"),
    "hd-khung-ke-hoach-nam-hoc-2026": ("drive:1ShQDPumy__jPc-ZZXRqucwvUh_voUTIZ",
                                       "https://ctsv.hust.edu.vn/so-tay-sv/77/ke-hoach-dao-tao-nam-hoc-2026-2027-va-cac-nam-truoc",
                                       77, "1ShQDPumy__jPc-ZZXRqucwvUh_voUTIZ"),
    # Coverage audit 2026-11-24: the 68 undergraduate programmes of 2026 (codes, school, quota), linked from
    # "Các ngành/chương trình tuyển sinh Đại học năm 2026" on hust.edu.vn.
    "hd-danh-muc-ctdt-2026": (
        "https://hust.edu.vn/uploads/sys/tuyen-sinh/2026_05/danh-muc-chuong-trinh-dao-tao-2026.pdf",
        "https://hust.edu.vn/vi/tuyen-sinh/nganh-tuyen-sinh/nganh-tuyen-sinh-dai-hoc-nam-2022-651865.html",
        None, "danh-muc-chuong-trinh-dao-tao-2026.pdf"),
    "qd5902-2023": ("https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_QDQC/Hocphi/2022-2023/QDHP%20GDTC-tu%2020223.pdf",
                    CTT + "41375", None, "QDHP%20GDTC-tu%2020223.pdf"),
}
CURATED =("decision_number", "issued_on", "decision_number_note", "supersedes", "signed_at", "notes")


def linking_page(session, page_url, document_id):
    """Return (html text with the links, rendered html to save)."""
    if document_id is None:
        text = session.get(page_url, timeout=60).text
        return text, text
    article = session.post(CTSV_API, json={"DocumentID": document_id}, timeout=30).json()
    assert article["RespCode"] == 0, article
    info = article["WebTitleInfo"]
    rendered = ("<!doctype html><html lang=\"vi\"><head><meta charset=\"utf-8\">"
                f"<title>{html.escape(info['Title'])}</title></head><body>"
                f"<!-- Rendered from HUST API {CTSV_API}, DocumentID={document_id}, page={page_url} -->"
                f"<h1>{html.escape(info['Title'])}</h1>{info['Description']}</body></html>")
    return info["Description"], rendered


def download(session, url):
    if url.startswith("drive:"):
        drive_id = url[6:]
        response = session.get("https://drive.google.com/uc",
                               params={"export": "download", "id": drive_id}, timeout=180)
        return response, f"https://drive.google.com/file/d/{drive_id}/view"
    fetch = url + ("&download=1" if "sharepoint.com" in url else "")
    return session.get(fetch, timeout=180), url


def docx_text(data: bytes) -> str:
    """Paragraph text of a .docx (word/document.xml): one line per paragraph, table cells in order,
    empty paragraphs dropped. Only the standard library is used."""
    import io
    import re
    import zipfile
    xml = zipfile.ZipFile(io.BytesIO(data)).read("word/document.xml").decode("utf-8")
    lines = []
    for paragraph in re.findall(r"<w:p[ >].*?</w:p>", xml, re.S):
        text = "".join(re.findall(r"<w:t(?: [^>]*)?>([^<]*)</w:t>", paragraph))
        text = html.unescape(text).strip()
        if text:
            lines.append(text)
    return "\n".join(lines) + "\n"


def save_docx(source_id, data, source_url, page_url, rendered, document_id):
    directory = ROOT / "data/corpus_sources" / source_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "linked_from.html").write_text(rendered, encoding="utf-8")
    (directory / "source.docx").write_bytes(data)
    (directory / "extracted.txt").write_text(docx_text(data), encoding="utf-8")
    meta = {"url": source_url, "linked_from": page_url, "retrieved_on": date.today().isoformat(),
            "sha256": hashlib.sha256(data).hexdigest(), "bytes": len(data),
            "content_type": "application/vnd.openxmlformats-officedocument.wordprocessingml.document"}
    if document_id is not None:
        meta["linked_from_api"] = CTSV_API
    (directory / "meta.json").write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{source_id}: docx, sha256={meta['sha256'][:12]}")


def fetch(session, source_id):
    url, page_url, document_id, marker = SOURCES[source_id]
    links_html, rendered = linking_page(session, page_url, document_id)
    hrefs = [a["href"] for a in BeautifulSoup(links_html, "html.parser").find_all("a", href=True)]
    assert any(marker in href.replace(" ", "%20") for href in hrefs), f"{source_id}: link not on {page_url}"
    response, source_url = download(session, url)
    response.raise_for_status()
    if url.lower().endswith(".docx") and response.content.startswith(b"PK"):
        save_docx(source_id, response.content, source_url, page_url, rendered, document_id)
        return
    if not response.content.startswith(b"%PDF-"):
        raise RuntimeError(f"{source_id}: not a PDF ({response.headers.get('content-type')})")
    directory = ROOT / "data/corpus_sources" / source_id
    directory.mkdir(parents=True, exist_ok=True)
    (directory / "linked_from.html").write_text(rendered, encoding="utf-8")
    pdf_path = directory / "source.pdf"
    # The new PDF replaces source.pdf only after it was read, together with extracted.txt and meta.json,
    # so a failure part-way never leaves a PDF whose sha256 differs from meta.json.
    staged = directory / "source.pdf.part"
    staged.write_bytes(response.content)
    try:
        texts, marks = read_pdf(staged)
        write_pdf_outputs(source_id, directory, staged, pdf_path, response.content, texts, marks,
                          source_url, page_url, document_id)
    finally:
        staged.unlink(missing_ok=True)


def read_pdf(path):
    with pdfplumber.open(path) as pdf:
        texts = [page.extract_text() or "" for page in pdf.pages]
        marks = []
        for page in pdf.pages[:2]:
            for annot in page.annots:
                value = annot["data"].get("V")
                if isinstance(value, dict) and value.get("M"):
                    raw = value["M"]
                    marks.append(raw.decode("ascii", "replace") if isinstance(raw, bytes) else str(raw))
    return texts, marks


def write_pdf_outputs(source_id, directory, staged, pdf_path, content, texts, marks, source_url, page_url, document_id):
    extracted = directory / "extracted.txt"
    keep_ocr = extracted.exists() and extracted.read_text(encoding="utf-8").startswith(OCR_RAW)
    meta = {
        "url": source_url,
        "linked_from": page_url,
        "retrieved_on": date.today().isoformat(),
        "sha256": hashlib.sha256(content).hexdigest(),
        "bytes": len(content),
        "content_type": "application/pdf",
        "pages": len(texts),
        "pdf_kind": "text" if all(len(t.strip()) > 100 for t in texts) else "mixed_or_scan",
        "signature_m_pages_1_2": marks,
    }
    if document_id is not None:
        meta["linked_from_api"] = CTSV_API
    meta_path = directory / "meta.json"
    if meta_path.exists():
        previous = json.loads(meta_path.read_text(encoding="utf-8-sig"))
        meta.update({k: previous[k] for k in CURATED if k in previous})
    staged.replace(pdf_path)
    if keep_ocr:
        print(f"{source_id}: keeping raw OCR text in extracted.txt (re-run scripts/ocr_pages.py to refresh)")
    else:
        extracted.write_text(
            "\n\n".join(f"===== PDF page {n} =====\n{t}" for n, t in enumerate(texts, 1)), encoding="utf-8")
    meta_path.write_text(json.dumps(meta, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"{source_id}: {len(texts)} pages, {meta['pdf_kind']}, sha256={meta['sha256'][:12]}, signatures={marks[:3]}")


def main(argv):
    session = requests.Session()
    session.headers["User-Agent"] = "Mozilla/5.0 (corpus fetch)"
    for source_id in argv or SOURCES:
        fetch(session, source_id)


if __name__ == "__main__":
    main(sys.argv[1:])

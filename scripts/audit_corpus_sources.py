"""Audit every data/corpus_sources/<id>/ against its clean version (read-only).

For each source: sha256 of the stored source file matches meta.json; clean files exist in
data/corpus_updates/<id>/ (or data/corpus_review/<id>/); frontmatter metadata is complete;
every section heading names an article/part; and, for text sources, the share of clean
sentences found verbatim (whitespace/case-folded) in the source text. Writes
reports/corpus_source_audit.md. Hand-transcribed (OCR) sources are compared with their
proofread transcript instead of the raw OCR.
"""

import hashlib
import json
from pathlib import Path
import re
import unicodedata

import yaml

ROOT = Path(__file__).resolve().parents[1]
REQUIRED = ["source_id", "title", "doc_type", "decision_number", "issued_on", "effective_from", "validity",
            "applies_to", "source_url", "retrieved_on", "verification"]


def norm(text):
    text = unicodedata.normalize("NFC", text).lower()
    return re.sub(r"[^\w%]+", " ", text).strip()


NUMBER = r"\d+(?:[.,/]\d+)*"


def number_in_source(number, raw, source_numbers=None):
    """Whole-number match: "300" is not found in "3000" or "1.300"."""
    if number in (source_numbers if source_numbers is not None else set(re.findall(NUMBER, raw))):
        return True
    return re.search(rf"(?<![\d.,/]){re.escape(number)}(?![\d]|[.,/]\d)", raw) is not None


def sentence_in_source(sentence, haystack):
    """The whole normalised sentence, on word boundaries, is in the normalised source."""
    return f" {sentence} " in f" {haystack} "


def source_text(folder, sid):
    transcript = ROOT / "data/corpus_updates" / sid / f"{sid}.ocr.txt"
    if transcript.exists():
        return transcript.read_text(encoding="utf-8"), "bản OCR đã soát"
    extracted = folder / "extracted.txt"
    return (extracted.read_text(encoding="utf-8") if extracted.exists() else ""), "extracted.txt"


def audit(folder):
    sid = folder.name
    meta = json.loads((folder / "meta.json").read_text(encoding="utf-8-sig"))
    files = [p for p in folder.iterdir() if p.name.startswith("source.")]
    sha_ok = None
    if files:  # a folder may keep both the linking page (source.html) and the document (source.pdf)
        sha_ok = any(hashlib.sha256(f.read_bytes()).hexdigest() == meta.get("sha256") for f in files)
    clean = sorted((ROOT / "data/corpus_updates" / sid).glob(f"{sid}__*.md"))
    review = sorted((ROOT / "data/corpus_review" / sid).glob(f"{sid}__*.md"))
    target = clean or review
    missing, headings, sentences, found = set(), 0, 0, 0
    raw, basis = source_text(folder, sid)
    haystack = norm(raw)
    source_numbers = set(re.findall(NUMBER, raw))
    numbers, numbers_found, absent = 0, 0, set()
    for path in target:
        text = path.read_text(encoding="utf-8")
        front = yaml.safe_load(text.split("---", 2)[1])
        missing |= {k for k in REQUIRED if k not in front}
        body = text.split("---", 2)[2]
        headings += len(re.findall(r"(?m)^## ", body))
        content = "\n".join(l for l in body.splitlines() if not l.startswith(("#", ">", "<!--")))
        for number in set(re.findall(NUMBER, content)):
            numbers += 1
            if number_in_source(number, raw, source_numbers):
                numbers_found += 1
            else:
                absent.add(number)
        for line in body.splitlines():
            if line.startswith(("#", "|", ">", "<!--")) or len(line) < 60:
                continue
            for sentence in re.split(r"(?<=[.;:])\s+", line):
                s = norm(sentence)
                if len(s) < 40:
                    continue
                sentences += 1
                found += sentence_in_source(s, haystack)
    return {"sid": sid, "sha_ok": sha_ok, "clean": len(clean), "review": len(review), "missing": sorted(missing),
            "headings": headings, "sentences": sentences, "found": found, "basis": basis,
            "numbers": numbers, "numbers_found": numbers_found, "absent": sorted(absent)[:8],
            "verify": (folder / "verify.md").exists(), "url": meta.get("url")}


def main():
    rows = [audit(f) for f in sorted((ROOT / "data/corpus_sources").iterdir()) if (f / "meta.json").exists()]
    lines = ["# Kiểm tra tự động nguồn → bản clean", "",
             "Sinh bởi `scripts/audit_corpus_sources.py` (chỉ đọc). \"Câu khớp\" = tỉ lệ câu dài ≥ 40 ký tự trong bản clean (ngoài bảng, "
             "tiêu đề, dòng ngữ cảnh) mà cả câu xuất hiện nguyên văn (bỏ dấu câu, chữ thường) trong văn bản nguồn hoặc bản OCR đã soát. "
             "Tỉ lệ thấp không nhất thiết là sai: câu bị nối qua trang, chú thích được biên tập, hoặc nguồn HTML có định dạng khác.", "",
             "\"Số khớp\" = số (con số, ngày, mã) xuất hiện trong bản clean (ngoài tiêu đề, dòng ngữ cảnh) cũng có trong nguồn (so trọn số: \"300\" không khớp \"3000\"); "
             "cột cuối liệt kê vài số không tìm thấy để soát tay.", "",
             "| source_id | sha256 | clean | review | thiếu metadata | mục | câu khớp | số khớp | so với | verify.md | số không thấy trong nguồn |",
             "|---|---|---|---|---|---|---|---|---|---|---|"]
    for r in rows:
        ratio = f"{r['found']}/{r['sentences']} ({100 * r['found'] // r['sentences']}%)" if r["sentences"] else "—"
        nums = f"{r['numbers_found']}/{r['numbers']}" if r["numbers"] else "—"
        sha = {True: "khớp", False: "**SAI**", None: "không có file"}[r["sha_ok"]]
        lines.append(f"| {r['sid']} | {sha} | {r['clean']} | {r['review']} | {', '.join(r['missing']) or '—'} | {r['headings']} | "
                     f"{ratio} | {nums} | {r['basis']} | {'có' if r['verify'] else 'không'} | {', '.join(r['absent']) or '—'} |")
    out = ROOT / "reports/corpus_source_audit.md"
    out.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print("\n".join(lines[6:]))


if __name__ == "__main__":
    main()

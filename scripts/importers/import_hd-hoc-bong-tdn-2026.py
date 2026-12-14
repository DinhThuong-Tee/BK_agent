"""Import Quy định học bổng Trần Đại Nghĩa, hỗ trợ khó khăn rủi ro đột xuất và hỗ trợ lãi suất vay vốn (2026).

Source: signed PDF (16 pages) on Google Drive, linked from item 9 of
https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung.
Decision number/date blank; page-1 signatures dated 01–02/10/2026. Điều 15:
applies from HK1 2026-2027 and replaces QĐ 10662/QĐ-ĐHBK ngày 30/8/2026.
Phụ lục I–VI are blank application forms; only their titles are indexed.
"""

from collections import defaultdict
from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._vn_pdf import (article_sections, sentence_case, decision_sections, load_meta, page_texts,
                                       repair_vietnamese, write_update)

SID = "hd-hoc-bong-tdn-2026"
LABEL = "Quy định học bổng Trần Đại Nghĩa 2026"
TOPICS = {"11_hoc_phi": [10, 11], "33_sau_dai_hoc": [6]}


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 16
        texts = page_texts(pdf)
    text, changes = repair_vietnamese("\n".join(texts[:8]))
    assert not changes, changes
    head, regulation = text.split("của Giám đốc Đại học Bách khoa Hà Nội)", 1)
    by_topic = defaultdict(list)
    by_topic["12_hoc_bong"] += decision_sections(
        head, LABEL, {1: "Ban hành Quy định", 2: "Hiệu lực và trách nhiệm thi hành"},
        "Bản PDF công bố để trống số và ngày quyết định; các chữ ký số trên trang 1 ghi ngày 01–02/10/2026.")
    topic_of = {n: t for t, ns in TOPICS.items() for n in ns}
    for number, section in article_sections(regulation, LABEL, 15):
        by_topic[topic_of.get(number, "12_hoc_bong")].append(section)

    forms, appendix = [], "\n".join(texts[8:])
    for match in re.finditer(r"(?m)^Phụ lục ([IVX]+)\n((?:[A-ZĐÀ-Ỹ ,\-]+\n)+)", appendix):
        forms.append(f"- Phụ lục {match[1]}: {sentence_case(match[2])}")
    assert len(forms) == 6, forms
    by_topic["12_hoc_bong"].append(
        f"## Phụ lục I–VI — {LABEL}: Danh mục mẫu đơn\n\n"
        "Các mẫu đơn kèm theo Quy định (Điều 9, 10, 11 nêu đối tượng dùng từng mẫu):\n\n" + "\n".join(forms))
    body = "\n".join(s for v in by_topic.values() for s in v)
    for needle in ("Điểm học tập trung bình của học kỳ liền trước (GPA) ≥ 2,0", "50 triệu đồng/năm học",
                   "5.000.000 đồng và 10.000.000 đồng/lần", "mức vay tối đa là 75 triệu đồng/kỳ",
                   "vào 7 tuần đầu của mỗi học kỳ", "Quyết định số 10662/QĐ-ĐHBK ngày 30/8/2026"):
        assert needle in body, needle
    front = {
        "source_id": SID,
        "title": "Quy định học bổng Trần Đại Nghĩa, hỗ trợ rủi ro đột xuất và hỗ trợ lãi suất vay vốn",
        "doc_type": "quy_dinh",
        "decision_number": None,
        "issued_on": "2026-10-02",
        "effective_from": "HK1 năm học 2026-2027 (Điều 15)",
        "supersedes": ["Quy định học bổng Trần Đại Nghĩa ban hành theo QĐ 10662/QĐ-ĐHBK ngày 30/8/2026 (Điều 15)"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc", "thac_si", "tien_si"], "cohorts": "tất cả các khóa đang học",
                       "programs": "theo Điều 2"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Quyết định Điều 1–2, Quy định Chương I–V Điều 1–15; Phụ lục I–VI (mẫu đơn) chỉ ghi tên.",
    }
    for topic, sections in sorted(by_topic.items()):
        write_update(SID, topic, front, sections)
    print(f"{SID}: 15 articles in {len(by_topic)} topics, {len(forms)} forms")


if __name__ == "__main__":
    main()

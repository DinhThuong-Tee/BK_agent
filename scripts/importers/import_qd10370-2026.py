"""Import Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK ngày 23/8/2026).

Source: signed PDF on Google Drive, linked from
https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026.
The published PDF leaves the decision number blank; 10370/QĐ-ĐHBK ngày 23/8/2026
is cited by the two other signed CTSV documents (see meta.json).
Text-only PDF (24 pages, 8 chapters, 52 articles); no tables.
"""

from collections import defaultdict
from pathlib import Path
import re
import sys

import pdfplumber

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.corpus_builder_v4 import normalize_pdf_lines
from scripts.importers._vn_pdf import (corpus_vocabulary, load_meta, page_texts,
                                       repair_vietnamese, verify_repairs, write_update)

SID = "qd10370-2026"
LABEL = "Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK)"

# Article -> topic, chosen by what students ask about each article.
TOPICS = {
    "01_quy_che": [1, 2, 3, 4, 5, 35, 36, 37, 38, 39, 52],
    "14_ky_luat": [6, 10, 11, 26, 27, 28, 29, 30, 31, 32, 33, 34],
    "16_ho_so_giay_to": [7],
    "28_hoat_dong": [8, 9, 16],
    "11_hoc_phi": [12, 20],
    "21_tu_van_tam_ly": [13, 18],
    "27_nghien_cuu": [14, 15],
    "25_viec_lam": [17],
    "19_nha_o": [19],
    "13_ren_luyen": [21, 22, 23, 24, 25],
    "17_don_vi_lien_he": list(range(40, 52)),
}


def split_regulation(text: str):
    """Yield (number, title, chapter, body) for Điều 1–52 of the Quy chế."""
    text = text.split("của Giám đốc đại học Bách khoa Hà Nội)", 1)[1]
    # Chapter headings: "Chương I" + an all-caps title line.
    chapters = {m.start(): f"Chương {m[1]}: {m[2].strip()}"
                for m in re.finditer(r"(?m)^Chương ([IVX]+)\n([^\n]+)$", text)}
    # Titles that wrap onto a second line continue with a lowercase word.
    heads = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)(?:\n(?=[a-zđàáảãạăằắẳẵặâầấẩẫậèéẻẽẹêềếểễệìíỉĩịòóỏõọôồốổỗộơờớởỡợùúủũụưừứửữựỳýỷỹỵ])([^\n]+))?", text))
    numbers = [int(m[1]) for m in heads]
    assert numbers == list(range(1, 53)), numbers
    for i, match in enumerate(heads):
        end = heads[i + 1].start() if i + 1 < len(heads) else len(text)
        body = text[match.end():end]
        body = re.sub(r"(?m)^Chương [IVX]+\n[^\n]+\n?", "", body).strip()
        title = match[2].strip() + (" " + match[3].strip() if match[3] else "")
        chapter = [name for pos, name in chapters.items() if pos < match.start()][-1]
        yield int(match[1]), title, chapter, body


def decision_articles(text: str) -> list[str]:
    head = text.split("QUY CHẾ\nCông tác sinh viên", 1)[0]
    lead = head.split("GIÁM ĐỐC ĐẠI HỌC BÁCH KHOA HÀ NỘI", 1)[1].split("QUYẾT ĐỊNH:", 1)[0].strip()
    decision = head.split("QUYẾT ĐỊNH:", 1)[1].split("Nơi nhận:", 1)[0]
    parts = re.split(r"(?m)^Điều (\d)\. ", decision)
    assert parts[1::2] == ["1", "2"], parts[1::2]
    titles = {1: "Ban hành Quy chế công tác sinh viên", 2: "Hiệu lực và trách nhiệm thi hành Quyết định"}
    sections = []
    for number, body in zip(parts[1::2], parts[2::2]):
        number = int(number)
        body = normalize_pdf_lines(body.strip())
        if number == 1:
            body = (f"{body}\n\n**Căn cứ ban hành:** {normalize_pdf_lines(lead)}\n\n"
                    "Bản PDF công bố để trống số và ngày quyết định; số 10370/QĐ-ĐHBK ngày 23/8/2026 "
                    "là số được hai văn bản ký số khác của Đại học Bách khoa Hà Nội viện dẫn "
                    "(Quy định khung xử lý kỷ luật sinh viên và Quy định đánh giá kết quả rèn luyện năm 2026).")
        sections.append(f"## Quyết định ban hành, Điều {number} — {LABEL}: {titles[number]}\n\n{body}")
    return sections


def main():
    meta, source = load_meta(SID)
    with pdfplumber.open(source) as pdf:
        assert len(pdf.pages) == 24
        raw = "\n".join(page_texts(pdf))
    text, changes = repair_vietnamese(raw)
    assert not changes, changes  # This PDF's text layer has correct diacritics.
    verify_repairs(raw, text, corpus_vocabulary())

    by_topic = defaultdict(list)
    by_topic["01_quy_che"].extend(decision_articles(text))
    topic_of = {n: t for t, ns in TOPICS.items() for n in ns}
    assert sorted(topic_of) == list(range(1, 53))
    count = 0
    for number, title, chapter, body in split_regulation(text):
        section = (f"## Điều {number} — {LABEL}: {title}\n\n"
                   f"Thuộc {chapter}.\n\n{normalize_pdf_lines(body)}")
        by_topic[topic_of[number]].append(section)
        count += 1

    front = {
        "source_id": SID,
        "title": "Quy chế công tác sinh viên",
        "doc_type": "quy_che",
        "decision_number": meta["decision_number"],
        "issued_on": meta["issued_on"],
        "effective_from": "ngày ký (Điều 52 khoản 1)",
        "supersedes": meta["supersedes"],
        "validity": "hien_hanh",
        "applies_to": {"level": ["dai_hoc"],
                       "cohorts": "tất cả các khóa đang học",
                       "programs": "đại học hình thức chính quy văn bằng thứ nhất (Điều 2 khoản 2)"},
        "source_url": meta["url"],
        "linked_from": meta["linked_from"],
        "retrieved_on": meta["retrieved_on"],
        "verification": "toan_van_pdf",
        "scope": "Toàn văn 24 trang: Quyết định ban hành Điều 1–2 và Quy chế Chương I–VIII, Điều 1–52.",
    }
    for topic, sections in sorted(by_topic.items()):
        write_update(SID, topic, front, sections)
    print(f"{SID}: {count} articles + 2 decision articles in {len(by_topic)} topics")


if __name__ == "__main__":
    main()

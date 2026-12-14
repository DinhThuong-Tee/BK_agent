"""Import HUST QĐ 7737/2024 on the specialist engineer programme."""

import random
import re
from pathlib import Path

import pdfplumber


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/corpus_sources/qd7737-2024/source.pdf"
URL = "https://storage.googleapis.com/hust-files/info-portal/files/DTDH_QDQC/Hoctap/03_%20Quy%20%C4%91%E1%BB%8Bnh%20%C4%91%C3%A0o%20t%E1%BA%A1o%20KS%20180%20TC_signed.pdf"  # moved from ctt.hust.edu.vn (closed); same sha256, see meta.json url_moved
OUT = ROOT / "data/corpus_updates/zz_zz_kscs_qd7737.md"


def nums(s):
    return re.findall(r"\d+(?:[.,]\d+)?", s)


def main():
    with pdfplumber.open(PDF) as pdf:
        assert len(pdf.pages) == 4
        decision = pdf.pages[0].extract_text() or ""
        annex = "\n".join(page.extract_text() or "" for page in pdf.pages[1:])
    matches = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", decision))
    assert [int(m[1]) for m in matches] == [1, 2]
    a1 = decision[matches[0].end():matches[1].start()].strip()
    a2 = decision[matches[1].end():].split("Nơi nhận:", 1)[0].strip()
    assert "III. Đối tượng xét tuyển" in annex and "60 tín chỉ" in annex
    annex = re.sub(r"(?m)^\s*\d{1,2}\s*$", "", annex).strip()
    sample = sorted(random.Random(20261114).sample([1, 2], 2))
    assert nums(a1) == nums(decision[matches[0].end():matches[1].start()].strip())
    assert nums(a2) == nums(decision[matches[1].end():].split("Nơi nhận:", 1)[0].strip())
    front = (
        "---\n"
        "topic: 07_chuong_trinh\n"
        "status: verified_pdf\n"
        "checked_on: '2026-11-14'\n"
        f"source_url: {URL}\n"
        "decision_number: 7737/QĐ-ĐHBK\n"
        "scope: Ban hành năm 2024; tính đến ngày 2026-11-14 chưa tìm thấy văn bản thay thế trên danh mục quy chế ĐTĐH, sổ tay CTSV và trang KSCS; QĐ 7737 còn được HUST viện dẫn trong quyết định KSCS năm 2025.\n"
        "---\n"
    )
    body = (
        "## Điều 1 — QĐ 7737/QĐ-ĐHBK: Ban hành bộ tiêu chí, khung CTĐT và đối tượng tuyển sinh KSCS\n\n"
        + a1 + "\n\n**Nội dung ban hành kèm Điều 1:**\n\n" + annex
        + "\n\n## Điều 2 — QĐ 7737/QĐ-ĐHBK: Hiệu lực và trách nhiệm thi hành\n\n" + a2 + "\n"
    )
    OUT.write_text(front + body, encoding="utf-8")
    print(f"Imported 2/2 decision articles and annex; numeric tokens checked for articles {sample}")


if __name__ == "__main__":
    main()

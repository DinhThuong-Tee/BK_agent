"""Import HUST's 2025 academic integrity regulation by article."""

from pathlib import Path
import re

import pdfplumber


ROOT = Path(__file__).resolve().parents[1]
PDF = ROOT / "data/corpus_sources/qd12333-2025/source.pdf"
URL = "https://sdh.hust.edu.vn/Upload/19/files/Quyche/2025/QD%20ban%20hanh%20LCHT2025.pdf"


def main():
    with pdfplumber.open(PDF) as pdf:
        assert len(pdf.pages) == 12
        text = "\n".join(page.extract_text() or "" for page in pdf.pages[1:])
    matches = list(re.finditer(r"(?m)^Điều (\d+)\. ([^\n]+)", text))
    assert [int(m[1]) for m in matches] == list(range(1, 17))
    articles = []
    for i, match in enumerate(matches):
        content = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
        content = re.sub(r"(?m)^\s*\d{1,2}\s*$", "", content)
        content = re.sub(r"(?m)^Chương [IVX]+\s*$", "", content)
        content = re.sub(r"\n{3,}", "\n\n", content).strip()
        assert len(content) > 30
        articles.append(f"## Điều {match[1]} — QĐ 12333/QĐ-ĐHBK: {match[2]}\n\n{content}")
    front = (
        "---\n"
        "topic: 14_ky_luat\n"
        "status: verified_pdf\n"
        "checked_on: '2026-11-13'\n"
        f"source_url: {URL}\n"
        "decision_number: 12333/QĐ-ĐHBK\n"
        "scope: Quy định liêm chính học thuật 2025; đối tượng gồm người học; hiệu lực theo Điều 15.\n"
        "---\n"
    )
    (ROOT / "data/corpus_updates/lcht2025_14_ky_luat.md").write_text(
        front + "\n\n".join(articles) + "\n", encoding="utf-8"
    )
    print("Imported 16 academic integrity articles")


if __name__ == "__main__":
    main()

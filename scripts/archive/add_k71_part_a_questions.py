"""Add three offline K71-a corpus retrieval questions."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "evals/corpus_questions.jsonl"
SID = "hd-ngoaingu-k71-2026"
CASES = [
    ("k71-main-language-korean", "Phụ lục I quy định ngoại ngữ chính nào cho CTĐT Tiếng Hàn Khoa học và Công nghệ K71?", "Phụ lục I — Quy định ngoại ngữ K71 (2026): Danh mục CTĐT và ngoại ngữ chính yêu cầu"),
    ("k71-ielts-bac-3-1", "Bảng 2.1 ngoại ngữ K71 quy đổi IELTS Academic mức nào sang Bậc 3.1?", "Phụ lục II Bảng 2.1 — Quy định ngoại ngữ K71 (2026): Quy đổi tương đương chứng chỉ tiếng Anh"),
    ("k71-transition-k70", "Điều 7 quy định thế nào về hiệu lực ngoại ngữ K71 đối với sinh viên K70 trở về trước?", "Điều 7 — Quy định ngoại ngữ K71 (2026): Hiệu lực thi hành"),
]


def main():
    cases = [json.loads(line) for line in PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = {case["id"] for case in cases}
    for case_id, question, section in CASES:
        if case_id not in ids:
            cases.append({"id": case_id, "topic": "09_ngoai_ngu", "question": question,
                          "expected": [{"source_id": SID, "section": section}]})
    PATH.write_text("".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases), encoding="utf-8")
    print("Added three K71-a questions")


if __name__ == "__main__":
    main()

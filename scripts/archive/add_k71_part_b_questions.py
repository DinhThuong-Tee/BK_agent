"""Add three offline K71-b corpus retrieval questions."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "evals/corpus_questions.jsonl"
SID = "hd-ngoaingu-k71-2026"
LABEL = "Quy định ngoại ngữ K71 (2026)"
CASES = [
    ("k71-standard-semester-3", "K71 chương trình chuẩn chưa học hoặc chưa được miễn Tiếng Anh cơ sở 3 phải làm gì khi đăng ký học kỳ 3?", "Phụ lục III Bảng 3.2", "Yêu cầu theo học kỳ và chuẩn ngoại ngữ đầu ra"),
    ("k71-elitech-fl1231", "Sinh viên K71 nhóm 2 của chương trình Elitech được xếp học phần FL1231 vào kỳ nào?", "Phụ lục IV Bảng 4.1", "Học phần tiếng Anh cơ bản và điều kiện miễn học của CTĐT Elitech, hợp tác quốc tế"),
    ("k71-troy-entry-english", "Chương trình hợp tác Đại học TROY K71 yêu cầu chứng chỉ tiếng Anh tối thiểu nào ở đầu khóa học?", "Phụ lục IV Bảng 4.3", "Yêu cầu chuẩn tiếng Anh CTĐT hợp tác với Đại học TROY, Hoa Kỳ"),
]


def main():
    cases = [json.loads(line) for line in PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = {case["id"] for case in cases}
    for case_id, question, appendix, title in CASES:
        if case_id not in ids:
            section = f"{appendix} — {LABEL}: {title}"
            cases.append({"id": case_id, "topic": "09_ngoai_ngu", "question": question,
                          "expected": [{"source_id": SID, "section": section}]})
    PATH.write_text("".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases), encoding="utf-8")
    print("Added three K71-b questions")


if __name__ == "__main__":
    main()

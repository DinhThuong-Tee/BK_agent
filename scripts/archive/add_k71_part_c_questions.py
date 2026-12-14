"""Add three offline K71-c corpus retrieval questions."""

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "evals/corpus_questions.jsonl"
SID = "hd-ngoaingu-k71-2026"
LABEL = "Quy định ngoại ngữ K71 (2026)"
CASES = [
    ("k71-french-pfiev-engineer", "K71 CTĐT Việt-Pháp PFIEV cần chuẩn tiếng Pháp hoặc tiếng Anh nào để xét tốt nghiệp kỹ sư chuyên sâu?", "Phụ lục V Bảng 5.2", "Yêu cầu tiếng Pháp theo học kỳ và chuẩn đầu ra của CTĐT Việt-Pháp PFIEV, CNTT Việt-Pháp"),
    ("k71-german-dsd-b1", "K71 chứng chỉ tiếng Đức DSD1 tương đương bậc Goethe-Zertifikat nào trong Bảng 6.2?", "Phụ lục VI Bảng 6.2", "Quy đổi chứng chỉ tiếng Đức Goethe-Zertifikat, TestDaF, DSD, TELC/ÖSD/HUSTGC cho CTĐT liên kết Đại học Leibniz Hannover"),
    ("k71-japanese-jlpt-n3", "K71 chứng chỉ tiếng Nhật JLPT N3 được xếp vào bậc mấy theo KNLNNVN?", "Phụ lục VII Bảng 7.4", "Xếp bậc chứng chỉ tiếng Nhật JLPT cho CTĐT Cơ điện tử Nagaoka, Hệ thống nhúng thông minh và IoT, Công nghệ thông tin Việt-Nhật"),
]


def main():
    cases = [json.loads(line) for line in PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    indexed = {case["id"]: case for case in cases}
    for case_id, question, appendix, title in CASES:
        section = f"{appendix} — {LABEL}: {title}"
        if case_id in indexed:
            indexed[case_id]["expected"] = [{"source_id": SID, "section": section}]
        else:
            cases.append({"id": case_id, "topic": "09_ngoai_ngu", "question": question,
                          "expected": [{"source_id": SID, "section": section}]})
    PATH.write_text("".join(json.dumps(case, ensure_ascii=False) + "\n" for case in cases), encoding="utf-8")
    print("Added three K71-c questions")


if __name__ == "__main__":
    main()

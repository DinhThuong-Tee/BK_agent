"""Create an offline coverage questionnaire spanning every corpus topic."""

import json
from pathlib import Path
import re

from scripts.rebuild_input import ROOT


def candidates(topic: str):
    items = []
    for path in sorted((ROOT / "input").glob(f"kb_{topic}__*.md")):
        text = path.read_text(encoding="utf-8")
        matches = list(re.finditer(r"(?m)^## (.+)$", text))
        for i, match in enumerate(matches):
            block = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)]
            source = re.search(r"Nguồn:\s*([A-Za-z0-9-]+)\s*;", block)
            if source and len(block) > 75:
                item = {"source_id": source[1], "section": match[1].strip()}
                if item not in items:
                    items.append(item)
    return items


def main():
    topics = json.loads((ROOT / "config/corpus_topics.json").read_text(encoding="utf-8"))
    questions = []
    for topic in topics:
        found = candidates(topic)
        for number in (1, 2):
            item = found[(number - 1) % len(found)] if found else None
            heading = item["section"] if item else topics[topic]["title"]
            question = (f"Em cần lưu ý gì về {heading}?" if number == 1
                        else f"Trong {topics[topic]['title']}, mục {heading} quy định điều gì?")
            row = {"id": f"q-{topic}-{number}", "topic": topic, "question": question,
                   "expected": [item] if item else []}
            if topic == "13_ren_luyen" and number == 2:
                row["question"] = "Khung điểm và thang xếp loại rèn luyện hiện hành của em là gì?"
                row["expected"] = []
                row["gap"] = "conduct-score"
            if not item:
                row["gap"] = f"topic-{topic}"
            questions.append(row)
    gap_questions = [
        ("fee-table-2026", "Mỗi tín chỉ năm học 2026–2027 em phải đóng bao nhiêu?"),
        ("foreign-appendix-i-k70", "Phụ lục I ngoại ngữ K70 quy định các học phần nào?"),
        ("foreign-k71", "Chứng chỉ ngoại ngữ K71 được quy đổi theo bảng nào?"),
        ("training-2023", "Em là khóa cũ thì còn theo Quy chế đào tạo 2023 không?"),
        ("student-affairs-2026", "Quy chế công tác sinh viên 2026 quy định quyền và nghĩa vụ gì?"),
        ("discipline-frame", "Mức kỷ luật khi vi phạm thi cử được xác định thế nào?"),
        ("conduct-score", "Điểm rèn luyện được chấm và xếp loại ra sao?"),
        ("scholarship-kkht", "Điều kiện xét học bổng khuyến khích học tập kỳ này là gì?"),
        ("fee-relief", "Em thuộc diện nào thì được miễn giảm học phí?"),
        ("credit-recognition", "Học phần ở chương trình khác được công nhận tín chỉ thế nào?"),
    ]
    for rid, question in gap_questions:
        questions.append({"id": f"gap-{rid}", "topic": None, "question": question,
                          "expected": [], "gap": rid})
    for index, case in enumerate((ROOT / "evals/regulations/real.jsonl").read_text(encoding="utf-8").splitlines()[:4], 1):
        data = json.loads(case)
        refs = data.get("acceptable_sources", [])
        questions.append({"id": f"real-{index}", "topic": data.get("category"),
                          "question": data["question"], "expected": refs,
                          **({"gap": "review-01"} if not refs else {})})
    assert len(questions) == 80
    (ROOT / "evals/corpus_questions.jsonl").write_text(
        "\n".join(json.dumps(row, ensure_ascii=False) for row in questions) + "\n", encoding="utf-8")
    print(f"Created {len(questions)} questions across {len(topics)} topics")


if __name__ == "__main__":
    main()

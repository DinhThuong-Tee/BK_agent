"""Add five offline retrieval cases for the audited QĐ 12006 fee tables."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
PATH = ROOT / "evals/corpus_questions.jsonl"
CASES = [
    ("fee-khoa-hoc-may-tinh-2026", "Học phí một TCHP ngành Khoa học máy tính hệ đại học chính quy chuẩn năm học 2026–2027 là bao nhiêu nghìn đồng?", "11_hoc_phi", "Phụ lục I mục I.1 — QĐ 12006/QĐ-ĐHBK: Học phí chương trình chuẩn đại học chính quy năm học 2026–2027"),
    ("fee-global-ict-2026", "Học phí một TCHP các học phần khác của Global ICT năm học 2026–2027 là bao nhiêu nghìn đồng?", "11_hoc_phi", "Phụ lục I mục I.2 — QĐ 12006/QĐ-ĐHBK: Học phí chương trình đặc biệt và ELITECH năm học 2026–2027"),
    ("fee-ipe-k70-2026", "Phí ghi danh và kiểm định chất lượng trường đối tác của IPE khóa K70 năm học 2026–2027 là bao nhiêu triệu đồng?", "11_hoc_phi", "Phụ lục I mục I.2 chú thích (2) — QĐ 12006/QĐ-ĐHBK: Phí IPE theo khóa năm học 2026–2027"),
    ("fee-troy-k71-2026", "Học phí TROY-BA khóa K71 năm học 2026–2027 là bao nhiêu triệu đồng mỗi học kỳ?", "11_hoc_phi", "Phụ lục I mục I.4 — QĐ 12006/QĐ-ĐHBK: Học phí TROY-BA và TROY-IT theo khóa năm học 2026–2027"),
    ("fee-thuc-tap-tot-nghiep-2026", "Thực tập tốt nghiệp hệ đại học chính quy năm học 2026–2027 quy đổi 1 TCHT thành bao nhiêu TCHP?", "11_hoc_phi", "Phụ lục II mục I — QĐ 12006/QĐ-ĐHBK: Quy đổi TCHT sang TCHP đại học chính quy năm học 2026–2027"),
]


def main():
    rows = [json.loads(line) for line in PATH.read_text(encoding="utf-8").splitlines() if line.strip()]
    ids = {row["id"] for row in rows}
    for case_id, question, topic, section in CASES:
        if case_id in ids:
            continue
        rows.append({"id": case_id, "topic": topic, "question": question,
                     "expected": [{"source_id": "qd12006-2026", "section": section}]})
    PATH.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    print("Added five QĐ 12006 table questions")


if __name__ == "__main__":
    main()

"""Resolve reviewed legacy eval labels; retain ambiguous labels for review."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
# Indexes refer to candidates in reports/corpus_eval_migration.json.
CHOICES = {
    ("phuc-tra-diem-noi-nop", "kb_04_phuc_khao_01.md"): [3],
    ("hoc-phi-dau-moi", "kb_11_hoc_phi_01.md"): [1, 3, 4],
    ("hoc-phi-dau-moi", "kb_17_don_vi_lien_he_01.md"): [0, 1],
    ("thu-tuc-bao-luu", "kb_05_bao_luu_thoi_hoc_03.md"): [1],
    ("ng003", "kb_09_ngoai_ngu_04.md"): [0],
    ("ts001", "kb_09_ngoai_ngu_03.md"): [1],
    ("ts002", "kb_10_tan_sinh_vien_03.md"): [1],
    ("ng_clarify_02", "kb_06_datn_tot_nghiep_09.md"): [2],
}


def main():
    migration = json.loads((ROOT / "reports/corpus_eval_migration.json").read_text(encoding="utf-8"))
    paths = list((ROOT / "evals/regulations").glob("*.jsonl"))
    cases = {path: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] for path in paths}
    report = ["# Quyết định nhãn eval C0", "", "Đối chiếu 28 nhãn với câu hỏi và section ứng viên. Nhãn thiếu section tương đương được giữ để người phụ trách quyết định.", "", "| Ca | Nhãn cũ | Quyết định | Lý do |", "|---|---|---|---|"]
    for item in migration["unmapped"]:
        key = item["case"], item["file"]
        selected = [item["candidates"][index] for index in CHOICES.get(key, [])]
        found = [(path, row) for path, rows in cases.items() for row in rows if row["id"] == item["case"] and item["file"] in row.get("unmapped_expected_sources", [])]
        assert len(found) == 1, key
        _, row = found[0]
        if selected:
            field = "acceptable_sources" if "acceptable_sources" in row else "expected_sources"
            for value in selected:
                if value not in row[field]:
                    row[field].append(value)
            row["unmapped_expected_sources"].remove(item["file"])
            if not row["unmapped_expected_sources"]:
                del row["unmapped_expected_sources"]
            decision = "<br>".join(f"{value['source_id']}: {value['section']}" for value in selected)
            reason = "Section ứng viên liên quan trực tiếp đến câu hỏi; giữ các nguồn đã ánh xạ trước đó."
        else:
            decision = "**Cần người quyết định**"
            reason = "Chưa xác nhận section ứng viên tương đương nhãn cũ; giữ nhãn chưa ánh xạ."
        report.append(f"| {item['case']} | {item['file']} | {decision} | {reason} |")
    for path, rows in cases.items():
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    (ROOT / "reports/corpus_eval_label_decisions.md").write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Reviewed {len(migration['unmapped'])} labels; mapped {len(CHOICES)}; retained {len(migration['unmapped']) - len(CHOICES)}")


if __name__ == "__main__":
    main()

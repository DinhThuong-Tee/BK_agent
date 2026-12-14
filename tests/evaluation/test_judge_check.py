import csv
import json
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from scripts import judge_check


def report_rows():
    rows = []
    for n in range(12):
        grades = {"app": (2, 2) if n % 2 else (1, 2), "graph_local": (1, 1) if n % 3 else (0, 1), "norag": (0, 0)}
        rows.append({"set": "real", "id": f"c{n}", "unanswerable": n == 11,
                     "answers": {m: {"text": f"{m} answer {n}"} for m in grades},
                     "judge": {"q": {m: {"correctness": g[0]} for m, g in grades.items()},
                               "g": {m: {"correctness": g[1]} for m, g in grades.items()}}})
    return rows


CASES = [{"set": "real", "id": f"c{n}", "question": f"question {n}", "reference": f"reference {n}"} for n in range(12)]


class JudgeCheckTest(unittest.TestCase):
    def test_make_is_blind_balanced_and_deterministic(self):
        with patch("scripts.benchmark_answers.load_cases", return_value=CASES):
            first = judge_check.pick(report_rows(), ["q", "g"], 4, 4, seed=1)
            second = judge_check.pick(report_rows(), ["q", "g"], 4, 4, seed=1)
        self.assertEqual(first, second)
        self.assertEqual(len(first), 8)
        self.assertNotIn("c11", {item["id"] for item in first})  # unanswerable cases are left out
        self.assertEqual(sum(item["grades"]["q"] != item["grades"]["g"] for item in first), 4)
        with TemporaryDirectory() as folder:
            out = Path(folder) / "check"
            judge_check.write_sheet(first, ["q", "g"], out)
            text = out.with_suffix(".csv").read_text(encoding="utf-8-sig")
            self.assertNotIn("graph_local", text.split("\n", 1)[1].replace("graph_local answer", ""))
            self.assertEqual(text.splitlines()[0].split(","), judge_check.COLUMNS)

    def test_score_agreement_and_bias(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "check"
            out.with_suffix(".key.json").write_text(json.dumps({"judges": ["q", "g"], "items": [
                {"stt": 1, "set": "real", "id": "a", "method": "app", "grades": {"q": 1, "g": 2}},
                {"stt": 2, "set": "real", "id": "b", "method": "app", "grades": {"q": 2, "g": 2}},
                {"stt": 3, "set": "real", "id": "c", "method": "norag", "grades": {"q": 0, "g": 2}}]}), encoding="utf-8")
            with out.with_suffix(".csv").open("w", encoding="utf-8-sig", newline="") as handle:
                writer = csv.writer(handle)
                writer.writerow(judge_check.COLUMNS)
                writer.writerows([[1, "q", "r", "a", "1", ""], [2, "q", "r", "a", "2", ""], [3, "q", "r", "a", "", ""]])
            result = judge_check.score(out.with_suffix(".csv"), out.with_suffix(".key.json"))
        self.assertEqual(result["graded"], 2)
        self.assertEqual(result["judges"]["q"]["exact"], 1.0)
        self.assertEqual(result["judges"]["g"]["exact"], 0.5)
        self.assertEqual(result["judges"]["g"]["bias"], 0.5)

    def test_grades_from_the_text_file(self):
        with TemporaryDirectory() as folder:
            sheet = Path(folder) / "check_diem.txt"
            sheet.write_text("# header: 0, 1 hoặc 2\n1: 2\n2: 0  # thiếu ý\n3: \n", encoding="utf-8")
            self.assertEqual(judge_check.read_grades(sheet), {1: 2, 2: 0})
            sheet.write_text("1: 5\n", encoding="utf-8")
            with self.assertRaises(ValueError):
                judge_check.read_grades(sheet)

    def test_score_rejects_a_bad_grade(self):
        with TemporaryDirectory() as folder:
            out = Path(folder) / "check"
            out.with_suffix(".key.json").write_text(json.dumps({"judges": ["q", "g"], "items": [
                {"stt": 1, "set": "real", "id": "a", "method": "app", "grades": {"q": 1, "g": 2}}]}), encoding="utf-8")
            out.with_suffix(".csv").write_text("stt,cau_hoi,dap_an_mau,cau_tra_loi,diem,ghi_chu\n1,q,r,a,3,\n",
                                               encoding="utf-8-sig")
            with self.assertRaises(ValueError):
                judge_check.score(out.with_suffix(".csv"), out.with_suffix(".key.json"))


if __name__ == "__main__":
    unittest.main()

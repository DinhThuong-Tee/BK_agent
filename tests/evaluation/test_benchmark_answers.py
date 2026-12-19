import unittest

from scripts.benchmark_answers import agreement, citation_scores, parse_faith, parse_judge, summarise, with_faith


def ref(source_id, section):
    return {"source_id": source_id, "section": section}


class ParseJudgeTest(unittest.TestCase):
    def test_reads_json_inside_text(self):
        data = parse_judge('Kết quả:\n```json\n{"correctness": 2, "refused": false, "reason": "ok"}\n```')
        self.assertEqual(data["correctness"], 2)

    def test_rejects_bad_values(self):
        self.assertIsNone(parse_judge('{"correctness": 3, "refused": false}'))
        self.assertIsNone(parse_judge('{"correctness": 1, "refused": "no"}'))
        self.assertIsNone(parse_judge("không có json"))


class CitationScoresTest(unittest.TestCase):
    labels = [ref("qd5445-2025", "Điều 10"), ref("S026", "Giới hạn tín chỉ")]
    passages = [ref("qd5445-2025", "Điều 10 — QĐ 5445"), ref("x", "y"), ref("S026", "Giới hạn tín chỉ")]

    def test_precision_recall_f1(self):
        scores = citation_scores(self.labels, self.passages, [1, 2, 2, 9])
        self.assertEqual(scores["citation_precision"], 0.5)
        self.assertEqual(scores["citation_recall"], 0.5)
        self.assertEqual(scores["citation_f1"], 0.5)

    def test_no_passage_used(self):
        scores = citation_scores(self.labels, self.passages, [])
        self.assertIsNone(scores["citation_precision"])
        self.assertEqual((scores["citation_recall"], scores["citation_f1"]), (0.0, 0.0))

    def test_no_labels(self):
        self.assertIsNone(citation_scores([], self.passages, [1])["citation_f1"])


def row(unanswerable, app, norag, second=None, rid="c", category="x"):
    verdicts = {"app": {"correctness": app[0], "refused": app[1], "faithful": True,
                        "citation_f1": 1.0, "citation_precision": 1.0, "citation_recall": 1.0},
                "norag": {"correctness": norag[0], "refused": norag[1]}}
    judge = {"q": verdicts}
    if second:
        judge["g"] = {"app": {"correctness": second[0], "refused": False},
                      "norag": {"correctness": second[1], "refused": False}}
    return {"id": rid, "category": category, "unanswerable": unanswerable,
            "answers": {"app": {"text": "a", "latency_ms": 10, "input_tokens": 5, "output_tokens": 1},
                        "norag": {"text": "b", "latency_ms": 20, "input_tokens": 3, "output_tokens": 1}},
            "judge": judge}


class FaithTest(unittest.TestCase):
    def test_faithful_comes_from_the_list(self):
        self.assertTrue(parse_faith('{"claims": 3, "unsupported": []}')["faithful"])
        data = parse_faith('{"claims": 3, "faithful": true, "unsupported": [{"claim": "a", "why": "b"}]}')
        self.assertEqual((data["faithful"], data["unsupported_claims"]), (False, 1))

    def test_rejects_bad_values(self):
        for text in ("", "không có json", '{"claims": 2}', '{"claims": 2, "unsupported": 1}'):
            self.assertIsNone(parse_faith(text))

    def test_old_main_call_fields_are_dropped(self):
        old = {"correctness": 2, "faithful": False, "unsupported_claims": 1}
        self.assertEqual(with_faith(old, None), {"correctness": 2})
        self.assertTrue(with_faith(old, {"faithful": True, "unsupported_claims": 0})["faithful"])
        self.assertEqual(with_faith({}, {"faithful": True}), {})


class SummariseTest(unittest.TestCase):
    def test_accuracy_on_answerable_only_and_refusals(self):
        rows = [row(False, (2, False), (0, False)), row(False, (1, False), (0, True)), row(True, (0, True), (0, False)),
                row(True, (0, None), (0, None))]  # last one: empty answers, never counted as a refusal
        summary = summarise(rows, ["app", "norag"], "q", resamples=100)
        app, norag = summary["methods"]["app"], summary["methods"]["norag"]
        self.assertEqual(summary["answerable"], 2)
        self.assertEqual(app["accuracy"]["mean"], 0.5)
        self.assertEqual(app["score"]["mean"], 0.75)
        self.assertEqual((app["correct_refusal"]["mean"], app["correct_refusal"]["n"]), (1.0, 1))
        self.assertEqual(norag["false_refusal"]["mean"], 0.5)
        self.assertEqual(app["answer_tokens"], {"input": 20, "output": 4})
        self.assertEqual(summary["mcnemar_accuracy"][0]["only_a"], 1)

    def test_ungraded_case_is_left_out(self):
        rows = [{"category": "x", "unanswerable": False, "answers": {"app": {"text": "a", "latency_ms": 1}},
                 "judge": {"q": {"app": {}}}}]
        self.assertEqual(summarise(rows, ["app"], "q", resamples=10)["graded_cases"], 0)


class AgreementTest(unittest.TestCase):
    def test_kappa_and_disagreements(self):
        rows = [row(False, (2, False), (0, False), second=(2, 0), rid="a"),
                row(False, (0, False), (2, False), second=(2, 2), rid="b"),
                row(True, (0, True), (0, True), second=(2, 2), rid="u")]  # unanswerable: left out
        result = agreement(rows, ["app", "norag"], "q", "g")
        self.assertEqual(result["methods"]["norag"], {"n": 2, "exact": 1.0, "kappa": 1.0})
        self.assertEqual(result["methods"]["app"]["exact"], 0.5)
        self.assertEqual(result["disagreements"], [{"id": "b", "method": "app", "first": 0, "second": 2}])


if __name__ == "__main__":
    unittest.main()

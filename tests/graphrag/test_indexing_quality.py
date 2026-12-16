import tempfile
import io
import logging
import json
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, patch

import pandas as pd

from app.skill_runtime.student_qa.indexing.indexing_quality import (
    ExtractionQualityError, audit_output, install_completion_guard, validate_records,
    normalize_records, source_summary, install_source_summarizer,
)

VALID = ('("entity"<|>A<|>MonHoc<|>Source-supported course)\n##\n'
         '("entity"<|>B<|>PhongBan<|>Source-supported department)\n##\n'
         '("relationship"<|>B<|>A<|>B manages A<|>8)\n##\n<|COMPLETE|>')


class RecordTests(unittest.TestCase):
    def test_layout_repairs_keep_records_and_descriptions(self):
        malformed = "```text\n" + VALID.replace("course)", "course") + "\n```"
        normalized, repairs = normalize_records(malformed, "stop")
        self.assertIn("closing_parenthesis", repairs)
        self.assertIn("outer_code_fence", repairs)
        self.assertEqual(validate_records(normalized, "stop", ["MonHoc", "PhongBan"]),
                         {"entities": 2, "relationships": 1})
        self.assertIn("Source-supported course", normalized)

    def test_normalization_never_accepts_truncation_or_invents_endpoints(self):
        for text, finish in [(VALID, "length"), (VALID.replace("<|COMPLETE|>", ""), "stop"),
                             ("We need to think.\n" + VALID, "stop")]:
            normalized, repairs = normalize_records(text, finish)
            self.assertEqual(normalized, text)
            self.assertEqual(repairs, [])
        broken = VALID.replace("<|>B<|>A<|>", "<|>MISSING<|>A<|>")
        normalized, _ = normalize_records(broken, "stop")
        with self.assertRaisesRegex(ExtractionQualityError, "unknown_relationship_endpoint"):
            validate_records(normalized, "stop", ["MonHoc", "PhongBan"])

    def test_balanced_quotes_and_spaces_resolve_exact_endpoint(self):
        text = VALID.replace('("entity"<|>A<|>', '("entity"<|> "A" <|>')
        normalized, _ = normalize_records(text, "stop")
        self.assertEqual(validate_records(normalized, "stop", ["MonHoc", "PhongBan"])["entities"], 2)

    def test_local_summary_keeps_conflicting_scopes_without_api(self):
        descriptions = ["K70: 30 credits", "K71: 40 credits", "K70: 30 credits"]
        prompt = "Entities: A\nDescription List: " + json.dumps(descriptions) + "\nOutput:"
        self.assertEqual(source_summary(prompt), "K70: 30 credits\nK71: 40 credits")
        with patch("graphrag_llm.completion.register_completion") as register:
            install_source_summarizer()
        model = object.__new__(register.call_args.args[1])
        with patch("litellm.completion") as network:
            result = model.completion(messages=prompt)
            network.assert_not_called()
        self.assertEqual(result.content, "K70: 30 credits\nK71: 40 credits")

    def test_valid_records_match_graphrag_parser(self):
        from graphrag.index.operations.extract_graph.graph_extractor import GraphExtractor
        counts = validate_records(VALID, "stop", ["MonHoc", "PhongBan"])
        entities, relationships = GraphExtractor._process_result(None, VALID, "chunk", "<|>", "##")
        self.assertEqual(counts, {"entities": len(entities), "relationships": len(relationships)})

    def test_rejects_known_failure_modes(self):
        for text, finish in [
            ("", "stop"), (VALID, "length"),
            ("We need to think about the document.\n" + VALID, "stop"),
            (VALID.replace("##\n<|COMPLETE|>", "<|COMPLETE|>"), "stop"),
            (VALID.replace("<|>B<|>A<|>", "<|>MISSING<|>A<|>"), "stop"),
            (VALID.replace("<|>8)", "<|>nan)"), "stop"),
            (VALID.replace("<|>MonHoc<|>", "<|>Unknown<|>"), "stop"),
            ("<|COMPLETE|>", "stop"),
        ]:
            with self.subTest(text=text[:30], finish=finish):
                with self.assertRaises(ExtractionQualityError):
                    validate_records(text, finish, ["MonHoc", "PhongBan"])

    def test_coverage_detects_silent_chunk_loss(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            pd.DataFrame({"id": ["doc"], "title": ["doc.md"]}).to_parquet(root / "documents.parquet")
            pd.DataFrame({"id": ["c1", "c2"], "document_id": ["doc", "doc"],
                          "n_tokens": [10, 10], "entity_ids": [["e1"], []],
                          "relationship_ids": [[], []]}).to_parquet(root / "text_units.parquet")
            pd.DataFrame({"id": ["e1"], "title": ["A"], "text_unit_ids": [["c1"]]}).to_parquet(root / "entities.parquet")
            pd.DataFrame({"id": [], "source": [], "target": [], "text_unit_ids": []}).to_parquet(root / "relationships.parquet")
            result = audit_output(root)
            self.assertFalse(result["passed"])
            self.assertEqual(result["chunks_without_entities"], 1)


class GuardTests(unittest.IsolatedAsyncioTestCase):
    async def test_reasoning_only_exhaustion_does_not_repeat_paid_request(self):
        events = []
        with patch("graphrag_llm.completion.register_completion") as register:
            install_completion_guard(["MonHoc"], events)
        model = object.__new__(register.call_args.args[1])
        response = SimpleNamespace(
            content="", choices=[SimpleNamespace(finish_reason="length")],
            usage=SimpleNamespace(model_dump=lambda: {
                "completion_tokens": 10000,
                "completion_tokens_details": {"reasoning_tokens": 10000},
            }),
        )
        with patch("graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async",
                   new_callable=AsyncMock, return_value=response) as request:
            with self.assertRaisesRegex(ExtractionQualityError, "reasoning_budget_exhausted"):
                await model.completion_async(messages="EXTRACTION_RECORDS_V3\nsource")
        self.assertEqual(request.await_count, 1)
        self.assertTrue(events[0]["terminal"])
        self.assertEqual(events[0]["status"], "reasoning_budget_exhausted")

    async def test_provider_503_is_recorded_without_exposing_message(self):
        events = []
        with patch("graphrag_llm.completion.register_completion") as register:
            install_completion_guard(["MonHoc"], events)
        model = object.__new__(register.call_args.args[1])
        class ProviderError(Exception):
            status_code = 503
        with patch("graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async",
                   new_callable=AsyncMock, side_effect=ProviderError("private provider message")) as request:
            with self.assertRaises(ProviderError):
                await model.completion_async(messages="EXTRACTION_RECORDS_V2\nsource")
        self.assertEqual(request.await_count, 1)
        self.assertEqual(events[0]["http_status"], 503)
        self.assertTrue(events[0]["terminal"])
        self.assertNotIn("private provider message", str(events))

    async def test_empty_summary_does_not_silently_pass(self):
        events = []
        with patch("graphrag_llm.completion.register_completion") as register:
            install_completion_guard(["MonHoc"], events)
        model = object.__new__(register.call_args.args[1])
        responses = [SimpleNamespace(content=text, choices=[SimpleNamespace(finish_reason="stop")])
                     for text in ["", "A source-grounded summary."]]
        with patch("graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async",
                   new_callable=AsyncMock, side_effect=responses):
            result = await model.completion_async(messages="Summarize descriptions")
        self.assertEqual(result.content, "A source-grounded summary.")
        self.assertEqual(events[0]["status"], "empty_summary")
        self.assertEqual(events[-1]["kind"], "summary")

    async def test_invalid_response_retries_with_new_messages(self):
        events = []
        with patch("graphrag_llm.completion.register_completion") as register:
            install_completion_guard(["MonHoc", "PhongBan"], events)
        cls = register.call_args.args[1]
        model = object.__new__(cls)
        response = lambda content: SimpleNamespace(
            content=content, choices=[SimpleNamespace(finish_reason="stop", message=SimpleNamespace(content=content))]
        )
        with patch("graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async",
                   new_callable=AsyncMock, side_effect=[response(""), response(VALID)]) as request:
            await model.completion_async(messages=[{"role": "user", "content": "EXTRACTION_RECORDS_V2\nsource"}])
            self.assertEqual(request.await_count, 2)
            self.assertNotEqual(request.call_args_list[0].kwargs["messages"],
                                request.call_args_list[1].kwargs["messages"])
        self.assertEqual(events[-1]["status"], "accepted")
        self.assertFalse(any(event.get("terminal") for event in events))

    async def test_repeated_bad_results_fail_after_one_repair(self):
        events = []
        with patch("graphrag_llm.completion.register_completion") as register:
            install_completion_guard(["MonHoc"], events)
        model = object.__new__(register.call_args.args[1])
        response = SimpleNamespace(content="", choices=[SimpleNamespace(finish_reason="length")])
        with patch("graphrag_llm.completion.lite_llm_completion.LiteLLMCompletion.completion_async",
                   new_callable=AsyncMock, return_value=response) as request:
            with self.assertRaises(ExtractionQualityError):
                await model.completion_async(messages="EXTRACTION_RECORDS_V2\nsource")
            self.assertEqual(request.await_count, 2)
        self.assertTrue(events[-1]["terminal"])


class ConsoleTests(unittest.TestCase):
    def test_graphrag_file_logger_writes_vietnamese_as_utf8(self):
        from scripts.index_entities import create_utf8_file_logger
        with tempfile.TemporaryDirectory() as tmp:
            handler = create_utf8_file_logger(base_dir=tmp, filename="indexing-engine.log")
            try:
                message = "Vui l\u00f2ng th\u1eed l\u1ea1i - l\u1ed7i 503"
                record = logging.LogRecord("graphrag", logging.ERROR, __file__, 1, message, (), None)
                handler.emit(record)
                handler.flush()
                self.assertEqual(handler.encoding, "utf-8")
                self.assertIn(message, (Path(tmp) / "indexing-engine.log").read_text(encoding="utf-8"))
            finally:
                handler.close()

    def test_vietnamese_logging_works_with_cp1252_startup_streams(self):
        from scripts.index_entities import configure_console_streams
        buffers = [io.BytesIO(), io.BytesIO()]
        streams = [io.TextIOWrapper(buffer, encoding="cp1252", errors="strict") for buffer in buffers]
        text = "Vui l\u00f2ng th\u1eed l\u1ea1i - l\u1ed7i 503"
        logger = logging.getLogger("test_console_utf8")
        try:
            with patch("sys.stdout", streams[0]), patch("sys.stderr", streams[1]):
                configure_console_streams()
                for stream in streams:
                    handler = logging.StreamHandler(stream)
                    logger.addHandler(handler)
                    try:
                        logger.error(text)
                    finally:
                        logger.removeHandler(handler)
                    stream.flush()
            for buffer in buffers:
                self.assertIn(text, buffer.getvalue().decode("utf-8"))
        finally:
            for stream in streams:
                stream.close()


if __name__ == "__main__":
    unittest.main()

from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
from unittest.mock import patch
import unittest

from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings


class ServiceEmptyResponseTests(unittest.TestCase):
    def test_empty_model_content_logs_metadata_only_and_falls_back(self):
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(
                input_dir=Path(temp), graph_enabled=False, deepseek_model="test-model"))
            response = SimpleNamespace(
                choices=[SimpleNamespace(message=SimpleNamespace(content=""), finish_reason="length")],
                usage=SimpleNamespace(prompt_tokens=25, completion_tokens=1600,
                                      completion_tokens_details=SimpleNamespace(reasoning_tokens=1600)),
            )
            client = SimpleNamespace(chat=SimpleNamespace(
                completions=SimpleNamespace(create=lambda **_: response)))
            with patch("app.skill_runtime.student_qa.service.OpenAI", return_value=client), patch.object(
                type(service.config), "deepseek_api_key", property(lambda _: "test-key")
            ), patch.object(type(service.config), "advisory_model", property(lambda _: "test-model")), \
                    patch.dict("os.environ", {"ADVISORY_FALLBACK_MODELS": ""}), \
                    self.assertLogs("app.skill_runtime.student_qa.service", level="WARNING") as captured:
                _, generated_by = service._generate("private-question", "private-context")

        self.assertEqual(generated_by, "grounded-fallback")
        self.assertEqual(len(captured.output), 1)
        line = captured.output[0]
        for item in ("model=test-model", "finish_reason=length", "prompt_tokens=25",
                     "completion_tokens=1600", "reasoning_tokens=1600", "content_length=0"):
            self.assertIn(item, line)
        for private in ("private-question", "private-context", "test-key"):
            self.assertNotIn(private, line)

    def test_advisory_request_leaves_room_for_reasoning(self):
        sent = {}
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"), finish_reason="stop")])

        def create(**kwargs):
            sent.update(kwargs)
            return response
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            for env, expected in [({}, 4000), ({"ADVISORY_MAX_TOKENS": "6000"}, 6000),
                                  ({"ADVISORY_MAX_TOKENS": "500"}, 1600), ({"ADVISORY_MAX_TOKENS": "x"}, 4000)]:
                with patch.dict("os.environ", env), patch("app.skill_runtime.student_qa.service.OpenAI", return_value=client), \
                        patch.object(type(service.config), "deepseek_api_key", property(lambda _: "k")):
                    if not env:
                        import os
                        os.environ.pop("ADVISORY_MAX_TOKENS", None)
                    self.assertEqual(service._generate("q", "c"), ("ok", "deepseek"))
                self.assertEqual(sent["max_tokens"], expected)

    def test_reseller_prefixed_deepseek_still_disables_thinking(self):
        from app.core.settings import is_deepseek
        self.assertTrue(is_deepseek("rouyea98/deepseek-flash"))
        self.assertTrue(is_deepseek("deepseek-chat"))
        self.assertFalse(is_deepseek("gpt-4o-mini"))
        self.assertFalse(is_deepseek("rouyea98/qwen3.8-max"))
        sent = {}
        response = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="ok"), finish_reason="stop")])
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(
            create=lambda **kw: sent.update(kw) or response)))
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            with patch.dict("os.environ", {"ADVISORY_MODEL": "rouyea98/deepseek-flash", "INTENT_DISABLE_THINKING": "true"}), \
                    patch("app.skill_runtime.student_qa.service.OpenAI", return_value=client), \
                    patch.object(type(service.config), "deepseek_api_key", property(lambda _: "k")):
                service._generate("q", "c")
        self.assertEqual(sent["extra_body"], {"thinking": {"type": "disabled"}})

    def test_fallback_model_answers_when_the_main_model_fails_or_is_empty(self):
        empty = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=""), finish_reason="length")],
                                usage=SimpleNamespace(prompt_tokens=1, completion_tokens=1, completion_tokens_details=None))
        good = SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="từ dự phòng"), finish_reason="stop")])
        env = {"ADVISORY_MODEL": "main-model", "ADVISORY_FALLBACK_MODELS": "backup-model, main-model ,"}
        for first in (RuntimeError("503 no channel"), empty):
            called = []

            def create(**kw):
                called.append(kw["model"])
                if kw["model"] == "main-model":
                    if isinstance(first, Exception):
                        raise first
                    return first
                return good
            client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
            with TemporaryDirectory() as temp:
                service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
                with patch.dict("os.environ", env), patch("app.skill_runtime.student_qa.service.OpenAI", return_value=client), \
                        patch.object(type(service.config), "deepseek_api_key", property(lambda _: "secret-key")), \
                        self.assertLogs("app.skill_runtime.student_qa.service", level="WARNING") as captured:
                    self.assertEqual(service._generate("q", "c"), ("từ dự phòng", "deepseek"))
            self.assertEqual(called, ["main-model", "backup-model"])  # duplicate of the main model dropped
            self.assertTrue(any("advisory_model_fallback_used model=backup-model" in line for line in captured.output))
            self.assertFalse(any("secret-key" in line or "503 no channel" in line for line in captured.output))

    def test_all_models_failing_returns_grounded_fallback(self):
        def create(**kw):
            raise RuntimeError("down")
        client = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            with patch.dict("os.environ", {"ADVISORY_MODEL": "a", "ADVISORY_FALLBACK_MODELS": "b"}), \
                    patch("app.skill_runtime.student_qa.service.OpenAI", return_value=client), \
                    patch.object(type(service.config), "deepseek_api_key", property(lambda _: "k")):
                _, generated_by = service._generate("q", "ngữ cảnh")
        self.assertEqual(generated_by, "grounded-fallback")


if __name__ == "__main__":
    unittest.main()


class NoRetrievalTests(unittest.TestCase):
    def test_no_model_call_when_nothing_is_retrieved(self):
        # Plan item Q2: chat_api answers 404 for an empty retrieval, so the model call was paid for nothing.
        from app.schemas import RetrievalMode, RetrievalStatus
        with TemporaryDirectory() as temp:
            service = StudentAdvisoryService(AppSettings(input_dir=Path(temp), graph_enabled=False))
            empty = SimpleNamespace(context="", citations=[], retrieval=RetrievalStatus(
                linear=False, graph=False, selected_mode=RetrievalMode.LINEAR, selection_reason="test"))
            with patch.object(service.regulations_tool, "search", return_value=empty), \
                    patch.object(service, "_generate", side_effect=AssertionError("model must not be called")):
                response = service.answer("xyz", RetrievalMode.AUTO)
        self.assertEqual(response.generated_by, "no-retrieval")
        self.assertFalse(response.retrieval.linear or response.retrieval.graph)

import io
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import PropertyMock, patch
from uuid import uuid4

from fastapi.testclient import TestClient

from app.core.chat import commands
from app.skill_runtime.custom_skills import skill_router, skills
from app.core.tasks.task_agent import reply
from app.main import app
from app.core.settings import AppSettings


def archive(skill_id, name, description, instructions, activation=None):
    metadata = {"id": skill_id, "version": "1.0.0", "name": name,
                "description": description, "capabilities": ["advisory"],
                "activation": activation or [],
                "references": [{"path": "examples/sample.md", "when": ["ôn thi"]}]}
    output = io.BytesIO()
    with zipfile.ZipFile(output, "w") as package:
        package.writestr("skill.yaml", __import__("yaml").safe_dump(metadata, allow_unicode=True))
        package.writestr("skill.md", instructions)
        package.writestr("examples/sample.md", "Ví dụ nạp có điều kiện.")
        package.writestr("tools/helper.py", "raise RuntimeError('must never run')")
    return output.getvalue()


class SkillRoutingTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        for target, value in [("app.skill_runtime.custom_skills.skills.DB_PATH", Path(self.temp.name) / "skills.sqlite3"),
                              ("app.skill_runtime.custom_skills.skills.SKILL_ROOT", Path(self.temp.name) / "skill")]:
            override = patch(target, value)
            override.start()
            self.addCleanup(override.stop)
        for name in ("deepseek_api_key", "intent_api_key"):
            override = patch.object(AppSettings, name, new_callable=PropertyMock, return_value="test-key")
            override.start()
            self.addCleanup(override.stop)
        self.client = TestClient(app)
        self.upload("study-plan", "Lập kế hoạch học", "Lập kế hoạch học và ôn thi.", "Hướng dẫn riêng cho study-plan")
        self.model_messages = []

        def create(**kwargs):
            self.model_messages.append(kwargs["messages"])
            return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content="Đã lập kế hoạch học."), finish_reason="stop")])

        fake_model = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))
        model_patch = patch("openai.OpenAI", return_value=fake_model)
        model_patch.start()
        self.addCleanup(model_patch.stop)
        task_patch = patch("app.main.agent.handle", return_value=None)
        task_patch.start()
        self.addCleanup(task_patch.stop)
        save_patch = patch("app.main.agent.remember_advisory")
        save_patch.start()
        self.addCleanup(save_patch.stop)

    def upload(self, skill_id, name, description, instructions):
        response = self.client.post("/v1/skills", content=archive(skill_id, name, description, instructions),
                                    headers={"Content-Type": "application/zip"})
        self.assertEqual(response.status_code, 201)
        version = response.json()["version"]
        published = self.client.post(f"/v1/skills/{skill_id}/versions/{version}/publish", json={})
        self.assertEqual(published.status_code, 200)

    def ask(self, question):
        return self.client.post("/v1/chat", json={"question": question, "session_id": str(uuid4()),
                                                  "request_id": str(uuid4())})

    def test_selected_skill_loads_instructions_and_conditional_reference(self):
        # «/skill <id>» is gone (owner, 2026-12-11); the selector is the one way into a user skill.
        choice = skill_router.SkillChoice(selected=["study-plan"], clear_match=True, reason="Cần kế hoạch ôn thi")
        with patch("app.skill_runtime.custom_skills.skill_router.decide", return_value=choice), \
             patch("app.skill_runtime.custom_skills.skills.log_skill_event") as logged:
            response = self.ask("Giúp tôi ôn thi 2 tuần")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Đã lập kế hoạch học.")
        prompt = self.model_messages[-1][-1]["content"]
        self.assertIn("Hướng dẫn riêng cho study-plan", prompt)
        self.assertIn("Ví dụ nạp có điều kiện", prompt)
        self.assertNotIn("must never run", prompt)
        self.assertEqual(logged.call_args.args[0], "automatic")
        self.assertIn("study-plan/examples/sample.md", logged.call_args.args[3])
        self.assertEqual(logged.call_args.args[4], "success")

    def test_automatic_semantic_selection_uses_metadata_only(self):
        seen = []
        def decide(question, catalog):
            seen.extend(catalog)
            return skill_router.SkillChoice(selected=["study-plan"], clear_match=True, reason="Người dùng cần kế hoạch học")
        with patch("app.skill_runtime.custom_skills.skill_router.decide", side_effect=decide):
            response = self.ask("Lập cho tôi kế hoạch ôn thi môn Giải tích trong 2 tuần")
        self.assertEqual(response.json()["answer"], "Đã lập kế hoạch học.")
        self.assertEqual(seen[0]["id"], "study-plan")
        self.assertNotIn("instructions", seen[0])
        self.assertNotIn("context", seen[0])

    def test_router_model_receives_metadata_not_skill_contents(self):
        ids, reason = skill_router.select_skills("Tạo lộ trình ôn Giải tích")
        self.assertEqual(ids, [])  # Fake model returns a reply, not valid router JSON: fail closed.
        self.assertEqual(reason, "router_error")
        routed_prompt = self.model_messages[-1][-1]["content"]
        self.assertIn("Lập kế hoạch học", routed_prompt)
        self.assertNotIn("Hướng dẫn riêng cho study-plan", routed_prompt)
        self.assertNotIn("Ví dụ nạp có điều kiện", routed_prompt)

    def test_regular_question_falls_back_to_rag(self):
        fallback = reply("Câu trả lời GraphRAG")
        fallback.retrieval.linear = True
        with patch("app.skill_runtime.custom_skills.skill_router.decide", return_value=skill_router.SkillChoice(selected=[], clear_match=False, reason="Không phù hợp")), \
             patch("app.main.service.answer", return_value=fallback) as answer:
            response = self.ask("Quy định xét tốt nghiệp là gì?")
        self.assertEqual(response.json()["answer"], "Câu trả lời GraphRAG")
        answer.assert_called_once()
        self.assertFalse(self.model_messages)

    def test_agent_orchestrator_is_opt_in_and_keeps_legacy_default(self):
        from app.schemas import RetrievalStatus, RetrievalMode
        fallback = reply("Câu trả lời qua orchestrator")
        fallback.generated_by = "deepagents-regulations-prototype"
        fallback.retrieval = RetrievalStatus(linear=True, graph=False, selected_mode=RetrievalMode.LINEAR,
                                             selection_reason="fake regulation evidence")
        fake_agent = SimpleNamespace(answer=lambda question, conversation_id, mode: fallback)
        with patch("app.core.chat.api.settings", SimpleNamespace(agent_orchestrator_enabled=True)), \
             patch("app.core.chat.api.select_skills", return_value=([], "no_custom_match")), \
             patch("app.skill_runtime.student_qa.orchestrator.RegulationsOrchestrator", return_value=fake_agent) as build:
            response = self.ask("Điều kiện tốt nghiệp là gì?")
        self.assertEqual(response.json()["answer"], "Câu trả lời qua orchestrator")
        self.assertEqual(response.json()["generated_by"], "deepagents-regulations-prototype")
        build.assert_called_once()

    def test_disabled_skill_is_not_eligible(self):
        self.client.patch("/v1/skills/study-plan", json={"enabled": False})
        fallback = reply("Luồng mặc định")
        fallback.retrieval.linear = True
        with patch("app.skill_runtime.custom_skills.skill_router.decide") as decide, patch("app.main.service.answer", return_value=fallback):
            response = self.ask("Lập kế hoạch ôn thi")
        self.assertEqual(response.json()["answer"], "Luồng mặc định")
        decide.assert_not_called()

    def test_slash_skill_is_plain_text_and_cannot_run_a_disabled_skill(self):
        self.client.patch("/v1/skills/study-plan", json={"enabled": False})
        fallback = reply("Luồng mặc định")
        fallback.retrieval.linear = True
        with patch("app.skill_runtime.custom_skills.skill_router.decide") as decide, \
             patch("app.main.service.answer", return_value=fallback) as answer:
            response = self.ask("/skill study-plan lập kế hoạch học")
        self.assertEqual(response.json()["answer"], "Luồng mặc định")
        decide.assert_not_called()  # no enabled skill: the selector has nothing to choose from
        answer.assert_called_once()
        self.assertFalse(self.model_messages)

    def test_slash_skill_with_unknown_id_goes_down_the_normal_chain(self):
        fallback = reply("Luồng GraphRAG")
        fallback.retrieval.linear = True
        with patch("app.skill_runtime.custom_skills.skill_router.decide", return_value=skill_router.SkillChoice(
                selected=[], clear_match=False, reason="Không phù hợp")) as decide, \
             patch("app.main.service.answer", return_value=fallback):
            response = self.ask("/skill does-not-exist lập kế hoạch")
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["answer"], "Luồng GraphRAG")
        self.assertNotIn("Không có skill", response.json()["answer"])
        self.assertEqual(decide.call_args.args[0], "/skill does-not-exist lập kế hoạch")

    def test_slash_skill_is_no_longer_a_command(self):
        for text in ("/skill study-plan", "/skill study-plan lập kế hoạch", "/skill student-qa học phí"):
            self.assertIsNone(commands.parse(text))
        fallback = reply("Luồng mặc định")
        fallback.retrieval.linear = True
        with patch("app.core.chat.api.select_skills", return_value=([], "no_custom_match")) as select, \
             patch("app.main.service.answer", return_value=fallback):
            response = self.ask("/skill study-plan")
        self.assertEqual(response.json()["answer"], "Luồng mặc định")  # not the old «Cú pháp: /skill …» usage
        select.assert_called_once()  # reached the user-skill selector, like any other message

    def test_multiple_matching_skills_are_combined(self):
        self.upload("exam-tips", "Mẹo ôn thi", "Hướng dẫn kỹ thuật ôn thi.", "Hướng dẫn riêng cho exam-tips")
        with patch("app.skill_runtime.custom_skills.skill_router.decide", return_value=skill_router.SkillChoice(
                selected=["study-plan", "exam-tips"], clear_match=True, reason="Hai nhu cầu độc lập")):
            response = self.ask("Lập kế hoạch và cho tôi mẹo ôn thi")
        self.assertEqual(response.json()["answer"], "Đã lập kế hoạch học.")
        prompt = self.model_messages[-1][-1]["content"]
        self.assertIn("Hướng dẫn riêng cho study-plan", prompt)
        self.assertIn("Hướng dẫn riêng cho exam-tips", prompt)

    def test_ambiguous_or_unknown_router_output_falls_back(self):
        fallback = reply("Luồng GraphRAG")
        fallback.retrieval.linear = True
        with patch("app.skill_runtime.custom_skills.skill_router.decide", return_value=skill_router.SkillChoice(
                selected=["not-installed"], clear_match=True, reason="Sai ID")), \
             patch("app.main.service.answer", return_value=fallback):
            response = self.ask("Câu hỏi bình thường")
        self.assertEqual(response.json()["answer"], "Luồng GraphRAG")

    def test_existing_task_agent_keeps_priority_over_auto_router(self):
        with patch("app.main.agent.handle", return_value=reply("Bản nháp lịch", "awaiting_confirmation")), \
             patch("app.core.chat.api.select_skills", side_effect=AssertionError("must not route task")):
            response = self.ask("Tạo lịch ôn thi ngày mai")
        self.assertEqual(response.json()["answer"], "Bản nháp lịch")


if __name__ == "__main__":
    unittest.main()

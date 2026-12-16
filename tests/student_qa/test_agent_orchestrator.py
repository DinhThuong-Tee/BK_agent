from __future__ import annotations

from pathlib import Path
from tempfile import TemporaryDirectory
from uuid import uuid4
import unittest

from langchain_core.language_models.chat_models import BaseChatModel
from langchain_core.messages import AIMessage
from langchain_core.outputs import ChatGeneration, ChatResult

from app.skill_runtime.student_qa.orchestrator import RegulationsOrchestrator
from app.schemas import RetrievalMode
from app.skill_runtime.student_qa.service import StudentAdvisoryService
from app.core.settings import AppSettings


class FakeToolCallingModel(BaseChatModel):
    responses: list[AIMessage]

    @property
    def _llm_type(self) -> str:
        return "fake-tool-calling"

    def bind_tools(self, tools, **kwargs):
        return self

    def _generate(self, messages, stop=None, run_manager=None, **kwargs):
        return ChatResult(generations=[ChatGeneration(message=self.responses.pop(0))])


class RegulationsOrchestratorTests(unittest.TestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.input_dir = self.root / "input"
        self.input_dir.mkdir()
        (self.input_dir / "review.md").write_text(
            "# Phúc tra điểm\n\nTrao đổi với giảng viên trước; sau đó nộp đơn cho khoa quản lý học phần.\n",
            encoding="utf-8",
        )
        self.service = StudentAdvisoryService(AppSettings(
            root=self.root, input_dir=self.input_dir, output_dir=self.root / "output",
            graph_enabled=False,
        ))

    def tearDown(self):
        self.temp.cleanup()

    def test_deep_agent_calls_only_the_regulation_tool_and_returns_its_citations(self):
        from langgraph.checkpoint.memory import InMemorySaver

        model = FakeToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{
                "name": "read_file",
                "args": {"file_path": "/skills/student-qa/SKILL.md", "limit": 1000},
                "id": "call-read-skill-1",
                "type": "tool_call",
            }]),
            AIMessage(content="", tool_calls=[{
                "name": "search_regulations",
                "args": {"query": "Đơn phúc tra điểm nộp ở đâu?"},
                "id": "call-regulation-1",
                "type": "tool_call",
            }]),
            AIMessage(content="Đơn nộp cho khoa quản lý học phần. Nguồn: review.md, Phúc tra điểm."),
        ])
        agent = RegulationsOrchestrator(self.service, model=model, checkpointer=InMemorySaver())
        conversation_id = str(uuid4())
        result = agent.answer("Đơn phúc tra điểm nộp ở đâu?", conversation_id, RetrievalMode.AUTO)
        if result is None:
            state = agent.agent.get_state({"configurable": {"thread_id": conversation_id}})
            messages = state.values.get("messages", [])
            self.fail("No regulation result; tool messages=" + repr([
                (getattr(message, "type", None), getattr(message, "name", None), str(message.content)[:500])
                for message in messages
            ]) + f"; tool_results={len(agent._tool_results)}")
        self.assertIsNotNone(result)
        self.assertEqual(result.generated_by, "deepagents-regulations-prototype")
        self.assertTrue(result.citations)
        self.assertEqual(result.citations[0].source, "review.md")
        self.assertEqual(result.retrieval.selected_mode, RetrievalMode.LINEAR)

    def test_agent_without_tool_evidence_returns_none_for_legacy_grounded_fallback(self):
        from langgraph.checkpoint.memory import InMemorySaver

        model = FakeToolCallingModel(responses=[AIMessage(content="An unsupported answer.")])
        agent = RegulationsOrchestrator(self.service, model=model, checkpointer=InMemorySaver())
        result = agent.answer("Câu hỏi không được truy xuất", str(uuid4()), RetrievalMode.AUTO)
        self.assertIsNone(result)

    def test_a_later_turn_without_a_search_does_not_reuse_earlier_citations(self):
        from langgraph.checkpoint.memory import InMemorySaver

        model = FakeToolCallingModel(responses=[
            AIMessage(content="", tool_calls=[{  # the search tool opens once the skill file is read
                "name": "read_file", "args": {"file_path": "/skills/student-qa/SKILL.md", "limit": 1000},
                "id": "call-read-skill-1", "type": "tool_call",
            }]),
            AIMessage(content="", tool_calls=[{
                "name": "search_regulations", "args": {"query": "Đơn phúc tra điểm nộp ở đâu?"},
                "id": "call-regulation-1", "type": "tool_call",
            }]),
            AIMessage(content="Đơn nộp cho khoa quản lý học phần."),
            AIMessage(content="Câu trả lời không có bằng chứng."),  # second turn: no tool call
        ])
        agent = RegulationsOrchestrator(self.service, model=model, checkpointer=InMemorySaver())
        conversation_id = str(uuid4())
        first = agent.answer("Đơn phúc tra điểm nộp ở đâu?", conversation_id, RetrievalMode.AUTO)
        self.assertIsNotNone(first)
        self.assertTrue(first.citations)
        second = agent.answer("Còn học phí thì sao?", conversation_id, RetrievalMode.AUTO)
        self.assertIsNone(second)  # the grounded path answers instead, with its own sources


if __name__ == "__main__":
    unittest.main()

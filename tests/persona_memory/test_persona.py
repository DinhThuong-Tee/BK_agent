"""The shared system prompt (app/core/agent/system_prompt.py) and the small-talk path: recognised by rules, answered by
the model (docs/system_prompt.md)."""
from datetime import datetime
from types import SimpleNamespace
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.agent import prompt_builder
from app.core.agent import system_prompt
from app.core.chat import api as chat_api
from app.core.persona import identity as persona
from app.core.tasks import intents as task_intents
from app.core.clock import LOCAL_TZ
from app.core.models import router as model_router
from app.core.progress import reporting_to
from app.main import app
from skills import registry


@pytest.mark.parametrize("text, kinds", [
    ("Xin chào", ["greeting"]),
    ("Helle", ["greeting"]),
    ("hello bot!!", ["greeting"]),
    ("hi bạn", ["greeting"]),
    ("Bạn là ai?", ["identity"]),
    ("bạn tên gì", ["identity"]),
    ("chào bạn, bạn là ai vậy", ["greeting", "identity"]),
    ("bạn làm được gì cho mình", ["capabilities"]),
    ("cảm ơn bạn nhiều nha", ["thanks"]),
    ("tạm biệt", ["bye"]),
    ("hế lô", ["greeting"]),
    ("chào buổi sáng", ["greeting"]),
    ("hello hihi", ["greeting"]),
    ("ai đấy", ["identity"]),
    ("bạn có khỏe không?", ["wellbeing"]),
    ("chào bạn, bạn khỏe không", ["greeting", "wellbeing"]),
])
def test_small_talk_is_recognised(text, kinds):
    assert persona.small_talk_kinds(text) == kinds


def test_wellbeing_has_its_own_guidance():
    task = persona.small_talk_task(["wellbeing"])
    assert persona.persona()["small_talk"]["wellbeing"].split("{")[0] in task


@pytest.mark.parametrize("text", [
    "chào bạn, điều kiện tốt nghiệp là gì?",   # a greeting with a real question takes the normal path
    "ok", "chốt", "hủy", "tiếp tục",           # draft controls are never small talk
    "hiểu rồi", "cháo",                         # "cháo" folds like "chào"
    "haha", "bạn khỏe không, lịch thi khi nào?", "ai được miễn học phí",
    "/trogiup", "",
    "xin chào " + "a" * 100,                    # too long to be only a greeting
])
def test_anything_else_is_not_small_talk(text):
    assert persona.small_talk_kinds(text) is None


def test_the_introduction_task_names_the_agent_and_the_model_gets_every_skill():
    task = persona.small_talk_task(["greeting", "identity"])
    assert persona.persona()["name"] in task and "«Kỹ năng của bạn»" in task
    assert "Chào lại" not in task                     # the introduction, not two greetings
    prompt = system_prompt.build_system_prompt(task)
    for name, _description, _command in registry.skill_summaries():
        assert name in prompt
    assert "{" not in task


def test_thanks_and_bye_are_both_answered():
    task = persona.small_talk_task(["thanks", "bye"])
    assert "cảm ơn" in task and "tạm biệt" in task


def test_the_system_prompt_has_every_section_in_order_and_the_task_last():
    prompt = system_prompt.build_system_prompt("NHIỆM VỤ RIÊNG", now=datetime(2026, 11, 30, 9, tzinfo=LOCAL_TZ))
    headings = ["# Danh tính", "# Kỹ năng của bạn", "# Cách làm việc", "# Giới hạn và an toàn", "# Cách trả lời",
                "# Nhiệm vụ của lượt này"]
    positions = [prompt.index(heading) for heading in headings]
    assert positions == sorted(positions)
    assert persona.persona()["name"] in prompt
    assert "Hỏi đáp sinh viên (lệnh /hoi)" in prompt          # the skills list comes from each SKILL.md
    assert "Lịch cá nhân:" in prompt and "/lich" not in prompt  # /hoi is the only command left (owner, 2026-12-11)
    assert prompt.index("NHIỆM VỤ RIÊNG") > positions[-1]
    assert prompt.endswith("Hôm nay là 30/11/2026 (giờ Việt Nam, UTC+7).")  # the only part that changes
    assert "{" not in prompt                                    # every placeholder filled


NOW = datetime(2026, 12, 3, 9, tzinfo=LOCAL_TZ)


def test_the_three_tiers_joined_are_the_prompt_and_only_the_last_one_holds_the_date():
    parts = system_prompt.build_system_prompt_parts("NHIỆM VỤ", now=NOW)
    assert list(parts) == ["stable", "context", "volatile"]
    assert "\n\n".join(parts.values()) == system_prompt.build_system_prompt("NHIỆM VỤ", now=NOW)
    assert parts["stable"].startswith("# Danh tính") and parts["stable"].endswith(prompt_builder.RESPONSE_STYLE_GUIDANCE)
    assert parts["context"] == "# Nhiệm vụ của lượt này\nNHIỆM VỤ"
    # «Về sinh viên» / «Trí nhớ», if any, then the date; the skills index and the days are for the agent loop only.
    assert parts["volatile"].endswith("Hôm nay là 03/12/2026 (giờ Việt Nam, UTC+7).")
    assert "# Các skill" not in parts["volatile"] and "# Ngày" not in parts["volatile"]
    later = system_prompt.build_system_prompt_parts("NHIỆM VỤ", now=datetime(2026, 12, 4, 9, tzinfo=LOCAL_TZ))
    assert later["stable"] == parts["stable"] and later["context"] == parts["context"]


def test_without_soul_md_the_identity_comes_from_persona_yaml():
    assert not prompt_builder.SOUL_FILE.exists()
    data = persona.persona()
    assert f"Bạn là {data['name']}, {data['role']}." in system_prompt.build_system_prompt(now=NOW)


@pytest.mark.parametrize("written", [
    "Bạn là Cú, trợ lý học tập kiệm lời.\nLuôn gọi mình là sếp.",
    "﻿# Danh tính\n\nBạn là Cú, trợ lý học tập kiệm lời.\nLuôn gọi mình là sếp.\n",   # BOM and its own heading
])
def test_soul_md_replaces_only_the_identity_body(written):
    prompt_builder.SOUL_FILE.write_text(written, encoding="utf-8")
    default = persona.persona()
    prompt = system_prompt.build_system_prompt("NHIỆM VỤ", now=NOW)
    assert prompt.startswith("# Danh tính\nBạn là Cú, trợ lý học tập kiệm lời.\nLuôn gọi mình là sếp.\n\n# Kỹ năng của bạn")
    assert prompt.count("# Danh tính") == 1
    assert f"Bạn là {default['name']}, {default['role']}" not in prompt
    for heading in ("# Cách làm việc", "# Giới hạn và an toàn", "# Cách trả lời", "# Nhiệm vụ của lượt này"):
        assert heading in prompt
    assert prompt.endswith("Hôm nay là 03/12/2026 (giờ Việt Nam, UTC+7).")


def test_soul_md_is_plain_text_capped_and_an_empty_file_is_ignored():
    prompt_builder.SOUL_FILE.write_text("Tên mình là {name}, việc hôm nay {task}. " + "x" * 5000, encoding="utf-8")
    prompt = system_prompt.build_system_prompt("NHIỆM VỤ", now=NOW)
    assert "Tên mình là {name}, việc hôm nay {task}." in prompt   # the owner's braces are not slots
    assert len(prompt_builder.load_soul_md()) == prompt_builder.SOUL_LIMIT
    prompt_builder.SOUL_FILE.write_text("  \n\n", encoding="utf-8")
    assert persona.persona()["name"] in system_prompt.build_system_prompt(now=NOW)


def test_the_greeting_keeps_the_name_from_persona_yaml():
    prompt_builder.SOUL_FILE.write_text("Bạn là Cú.", encoding="utf-8")
    assert persona.persona()["name"] in persona.small_talk_task(["identity"])


@pytest.fixture
def client():
    with TestClient(app) as http, patch.object(task_intents, "semantic_extract", side_effect=AssertionError("no model")):
        yield http


def _chunk(text):
    return SimpleNamespace(choices=[SimpleNamespace(delta=SimpleNamespace(content=text), finish_reason=None)])


def _fake_model(seen: list, reply="Chào bạn! Mình là BK-Copilot."):
    def create(**request):
        seen.append(request)
        if request.get("stream"):
            return iter([_chunk(reply[:6]), _chunk(reply[6:])])
        return SimpleNamespace(choices=[SimpleNamespace(message=SimpleNamespace(content=reply))])
    return SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=create)))


def test_a_greeting_is_answered_by_the_model_without_the_intent_model_the_router_or_the_regulations(client):
    body = {"question": "Xin chào", "session_id": str(uuid4()), "request_id": str(uuid4())}
    seen: list = []
    with patch.object(chat_api.llm, "make_client", return_value=_fake_model(seen)), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("no skill router")), \
         patch.object(chat_api.service, "answer", side_effect=AssertionError("no regulations search")):
        result = client.post("/v1/chat", json=body).json()
        again = client.post("/v1/chat", json=body).json()   # the same request_id replays the same answer
    assert result["answer"] == "Chào bạn! Mình là BK-Copilot."
    assert result["generated_by"] == "persona" and result["task_status"] == "done"
    assert again["answer"] == result["answer"] and len(seen) == 1
    system = seen[0]["messages"][0]["content"]
    assert system.startswith("# Danh tính") and "chỉ là lời chào hỏi" in system
    assert seen[0]["messages"][1] == {"role": "user", "content": "Xin chào"}


def test_a_greeting_streams_the_model_text():
    shown: list = []
    with patch.object(chat_api.llm, "make_client", return_value=_fake_model([])), \
         reporting_to(lambda kind, text: shown.append(text) if kind == "answer" else None):
        answer = chat_api.small_talk_answer("hello", ["greeting"])
    assert shown == ["Chào b", "Chào bạn! Mình là BK-Copilot."]
    assert answer == "Chào bạn! Mình là BK-Copilot."


def test_a_greeting_the_model_cannot_answer_stops_the_turn_with_the_reason():
    broken = SimpleNamespace(chat=SimpleNamespace(completions=SimpleNamespace(create=lambda **_: (_ for _ in ()).throw(TimeoutError()))))
    with patch.object(chat_api.llm, "make_client", return_value=broken), pytest.raises(model_router.ModelFailed):
        chat_api.small_talk_answer("xin chào", ["greeting"])
    with patch.object(chat_api.llm, "make_client", return_value=_fake_model([], reply="  ")), \
         pytest.raises(model_router.ModelFailed, match="rỗng"):
        chat_api.small_talk_answer("xin chào", ["greeting"])


def test_a_greeting_with_a_question_still_goes_to_the_regulations(client):
    from tests.chat.test_chat_commands import reply_with_sources
    body = {"question": "chào bạn, điều kiện tốt nghiệp là gì?", "session_id": str(uuid4()), "request_id": str(uuid4())}
    with patch.object(chat_api, "select_skills", return_value=([], "none")), \
         patch.object(chat_api.agent, "handle", return_value=None), \
         patch.object(chat_api.service, "answer", return_value=reply_with_sources()) as answer:
        client.post("/v1/chat", json=body)
    assert answer.called


def test_a_user_skill_answer_gets_the_persona_prompt(monkeypatch):
    from app.skill_runtime.custom_skills import skills
    monkeypatch.setattr(system_prompt, "build_system_prompt", lambda system_message=None, now=None: "PERSONA " + system_message)
    monkeypatch.setattr(skills, "get_enabled_skill", lambda skill_id, question="": {
        "name": "Kế hoạch", "instructions": "Lập kế hoạch học.", "context": "", "loaded_files": ["skill.md"]})
    monkeypatch.setattr(skills, "log_skill_event", lambda *args: None)
    with patch("app.core.models.llm.first_answer", return_value=("ok", None)) as first:
        skills.execute_skills(["plan"], "lập kế hoạch", "automatic", "test")
    system = first.call_args.kwargs["messages"][0]["content"]
    assert system.startswith("PERSONA ") and "/hoi" in system   # the skill's own rules stay, as the task block

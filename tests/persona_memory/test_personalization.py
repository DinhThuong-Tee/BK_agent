"""«Cá nhân hóa» (app/core/persona/personalization.py): saved on this machine, added to the system prompt before the task."""
from datetime import datetime

from fastapi.testclient import TestClient

from app.core.agent import system_prompt
from app.core.persona import identity as persona
from app.core.persona import personalization
from app.core.clock import LOCAL_TZ
from app.main import app

NOW = datetime(2026, 12, 2, 9, tzinfo=LOCAL_TZ)
PAGE = {"Origin": "http://127.0.0.1:8000", "Content-Type": "application/json"}


def test_nothing_set_leaves_the_prompt_unchanged():
    prompt = system_prompt.build_system_prompt("NHIỆM VỤ", now=NOW)
    assert "# Về sinh viên" not in prompt
    assert "\n\n\n" not in prompt
    assert "{personal}" not in prompt


def test_the_settings_go_before_the_task_and_keep_the_date_last():
    personalization.save({"name": "Hoàng", "about": "K68, ngành Khoa học máy tính\n\n\n\nmuốn tốt nghiệp sớm",
                          "style": "concise", "instructions": "Trả lời bằng {task} và {today} như chữ thường"})
    prompt = system_prompt.build_system_prompt("NHIỆM VỤ", now=NOW)
    block = prompt.index("# Về sinh viên")
    assert prompt.index("# Nhiệm vụ của lượt này") < block < prompt.index("Hôm nay là")   # volatile tier, as in Hermes
    assert "Gọi sinh viên là: Hoàng" in prompt
    assert "  K68, ngành Khoa học máy tính\n  muốn tốt nghiệp sớm" in prompt
    assert personalization.STYLE_RULES["concise"] in prompt
    assert "Trả lời bằng {task} và {today} như chữ thường" in prompt   # the owner's text is not a template
    assert "không thay đổi phần Giới hạn và an toàn" in prompt
    assert prompt.endswith("Hôm nay là 02/12/2026 (giờ Việt Nam, UTC+7).")


def test_the_greeting_uses_the_chosen_name():
    assert "gọi sinh viên là bạn" in persona.small_talk_task(["greeting"])
    personalization.save({"name": "Hoàng"})
    assert "gọi sinh viên là Hoàng" in persona.small_talk_task(["greeting"])


def test_a_broken_file_reads_as_empty(tmp_path):
    personalization.SETTINGS_FILE.write_text("{not json", encoding="utf-8")
    assert personalization.load() == {"name": "", "cohort": "", "level": "", "about": "", "style": "default", "instructions": ""}


def test_the_api_saves_and_reads_back():
    client = TestClient(app)
    empty = client.get("/v1/personalization").json()
    assert empty["name"] == "" and empty["style"] == "default" and empty["styles"]["concise"] == "Ngắn gọn"
    saved = client.put("/v1/personalization", headers=PAGE,
                       json={"name": "  Hoàng  ", "about": "", "style": "detailed", "instructions": ""})
    assert saved.status_code == 200 and saved.json()["name"] == "Hoàng"
    assert client.get("/v1/personalization").json()["style"] == "detailed"


def test_the_api_refuses_other_sites_bad_values_and_form_posts():
    client = TestClient(app)
    assert client.put("/v1/personalization", headers={**PAGE, "Origin": "https://evil.example"}, json={}).status_code == 403
    assert client.put("/v1/personalization", headers=PAGE, json={"style": "loud"}).status_code == 422
    assert client.put("/v1/personalization", headers=PAGE, json={"name": "x" * 41}).status_code == 422
    assert client.put("/v1/personalization", headers=PAGE, json={"extra": 1}).status_code == 422
    assert client.put("/v1/personalization", headers={"Origin": "http://127.0.0.1:8000"}, content="name=x").status_code == 415


def test_cohort_and_level_are_saved_shown_to_the_model_and_checked():
    client = TestClient(app)
    saved = client.put("/v1/personalization", headers=PAGE, json={"cohort": "k 68", "level": "ky_su_chuyen_sau"}).json()
    assert saved["cohort"] == "K68" and saved["level"] == "ky_su_chuyen_sau" and saved["levels"]["thac_si"] == "Thạc sĩ"
    prompt = system_prompt.build_system_prompt(now=NOW)
    assert "- Khóa: K68" in prompt and "- Bậc học: Kỹ sư chuyên sâu" in prompt
    refused = client.put("/v1/personalization", headers=PAGE, json={"cohort": "năm 3"})
    assert refused.status_code == 422 and "K68" in refused.json()["detail"]
    assert client.put("/v1/personalization", headers=PAGE, json={"level": "lop 12"}).status_code == 422


def test_a_chat_turn_carries_the_search_profile_and_nothing_else_does():
    from app.core.chat import api as chat_api
    from app.schemas import ChatRequest

    seen = []
    personalization.save({"cohort": "K71", "level": "dai_hoc"})
    chat_api.one_turn(lambda request, http: seen.append(personalization.search_profile.get()), ChatRequest(question="hi"), None)
    assert seen == [personalization.SearchProfile(71, "dai_hoc")]
    assert personalization.search_profile.get() is None                 # evals and POST /retrieval stay impersonal
    personalization.save({})
    chat_api.one_turn(lambda request, http: seen.append(personalization.search_profile.get()), ChatRequest(question="hi"), None)
    assert seen[-1] is None

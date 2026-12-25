"""Handoffs between skills (skill_specs 5 and 7.0 step 10): what one skill just gave is used by the next request,
so the student does not repeat it. No model: intents are given by hand and the intent model's client is mocked."""
from datetime import datetime, timedelta
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.core.agent import run_end
from app.core.agent import runtime as agent_runtime
from app.core.chat import api as chat_api
from app.core.tasks import advisory_memory
from app.core.tasks import intents as task_intents
from app.core.tasks.task_agent import TaskAgent
from app.core.skills.api import Turn
from app.core.tasks.helpers import prepare_events, reply
from app.core.tasks.intent_schema import Intent
from app.schemas import ChatRequest, Citation
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.student_requests import routing as form_routing

NOW = datetime(2026, 11, 27, 9, 0, tzinfo=ZoneInfo("Asia/Ho_Chi_Minh"))


@pytest.fixture(autouse=True)
def isolated_chat_store(tmp_path, monkeypatch):
    monkeypatch.setattr(chat_api.chat_store, "DB_PATH", tmp_path / "chat.db")
    monkeypatch.setattr(chat_api.chat_store, "postgres_url", lambda: "")


def asked(question, session):
    return ChatRequest(question=question, session_id=session, request_id=uuid4())


def form_template(response):
    return next(action["template_id"] for action in response.model_dump(mode="json")["actions"]
                if action["type"] == "student_request_form")


# student-qa → student-requests (T-X-01)

def cited(article, title, source_id="qd-dao-tao"):
    return Citation(id=f"{source_id}#{article}", source=f"{source_id}.md", section=article, excerpt="Sinh viên được nghỉ…",
                    score=0.9, article=article, source_id=source_id, title=title, url="https://ctt.hust.edu.vn/qd")


def test_a_named_template_wins_over_the_earlier_topic():
    found = form_routing.match(Turn(question="Soạn đơn phúc tra giúp mình", advisory_topic="Muốn bảo lưu thì sao?"))
    assert found.data["template_id"] == "grade_review"
    found = form_routing.match(Turn(question="Soạn đơn giúp mình", advisory_topic="Điểm danh có tính vào điểm không?"))
    assert found.data["template_id"] == ""  # the topic names no procedure: the card lists the templates


def run_form(state, arguments, now=NOW):
    """One agent run that only opens a form card, on a chat in ``state``."""
    agent_runtime.decide, real = (lambda context, timeout: agent_runtime.Decision(tool="open_request_form",
                                                                                  arguments=arguments)), agent_runtime.decide
    try:
        return agent_runtime.run(TaskAgent(), Intent(action="agent_run"), state, str(uuid4()), now,
                                 "Soạn đơn giúp mình", "")
    finally:
        agent_runtime.decide = real


def test_the_form_card_cites_the_regulations_answer_before_it(monkeypatch):
    topic = "Muốn bảo lưu thì cần giấy tờ gì?"
    state = {"pending": None, "history": []}
    monkeypatch.setattr(run_end.agent_answer, "answering_tool", lambda trace: ("search_regulations", {}))
    monkeypatch.setattr(run_end.agent_answer, "compose",
                        lambda *args, **kwargs: reply("Cần đơn.").model_copy(update={"citations": [cited("Điều 17", "Quy chế đào tạo")]}))
    run_end.answer({"goal": topic, "trace": []}, state, "", NOW, lambda: None)
    assert state["advisory_topic"] == topic and len(state["advisory_sources"]) == 1

    result = run_form(state, {})
    assert form_template(result) == "leave"
    assert "Theo câu hỏi vừa rồi" in result.answer and "Căn cứ từ câu trả lời trước: Điều 17" in result.answer
    assert [citation.article for citation in result.citations] == ["Điều 17"]

    other = run_form(state, {"template_id": "grade_review"})  # another procedure: that rule is not its ground
    assert "Căn cứ" not in other.answer and not other.citations


def test_an_old_regulations_answer_no_longer_names_the_form(monkeypatch):
    topic = "Muốn bảo lưu thì cần giấy tờ gì?"
    state = {"pending": None, "history": []}
    monkeypatch.setattr(run_end.agent_answer, "answering_tool", lambda trace: ("search_regulations", {}))
    monkeypatch.setattr(run_end.agent_answer, "compose",
                        lambda *args, **kwargs: reply("Cần đơn.").model_copy(update={"citations": [cited("Điều 17", "Quy chế")]}))
    run_end.answer({"goal": topic, "trace": []}, state, "", NOW, lambda: None)
    assert form_template(run_form(state, {}, NOW + timedelta(minutes=30))) == "leave"
    late = run_form(state, {}, NOW + timedelta(days=3))
    assert form_template(late) is None and "vừa rồi" not in late.answer and not late.citations  # the templates' list
    run_end.answer({"goal": "Còn K67 thì sao?", "trace": []}, state, "", NOW + timedelta(days=3), lambda: None)
    assert state["advisory_topic"] == "Còn K67 thì sao?"  # nor does a follow-up go on from it


def test_thanks_keep_the_topic_but_not_its_age(monkeypatch):
    session, agent, topic = uuid4(), TaskAgent(), "Muốn bảo lưu thì cần giấy tờ gì?"
    clock = advisory_memory.clock
    monkeypatch.setattr(clock, "now_local", lambda: NOW)
    agent.remember_advisory(asked(topic, session),
                            reply("Cần đơn.").model_copy(update={"citations": [cited("Điều 17", "Quy chế")]}), topic=topic)
    monkeypatch.setattr(clock, "now_local", lambda: NOW + timedelta(minutes=50))
    agent.remember_advisory(asked("Cảm ơn bạn", session), reply("Không có gì!"), topic=topic)
    state = chat_api.chat_store.get_state(str(session))
    assert advisory_memory.fresh_advisory(state, NOW + timedelta(minutes=50))["topic"] == topic
    assert advisory_memory.fresh_advisory(state, NOW + timedelta(minutes=70)) == {}


def test_the_card_under_an_answer_keeps_the_source_it_names(monkeypatch):
    card = reply("Căn cứ từ câu trả lời trước: Điều 17.").model_copy(update={"citations": [cited("Điều 17", "Quy chế")]})
    own = [cited("Điều 20", "Quy chế"), cited("Điều 17", "Quy chế")]
    monkeypatch.setattr(run_end.agent_answer, "answering_tool", lambda trace: ("search_regulations", {}))
    for cites, expected in ((own[:1], ["Điều 20", "Điều 17"]), (own, ["Điều 20", "Điều 17"])):
        monkeypatch.setattr(run_end.agent_answer, "compose", lambda *args, cites=cites, **kwargs:
                            reply("Tối đa 3 học kỳ.").model_copy(update={"citations": cites}))
        both = run_end.with_answer({"goal": "Nghỉ tối đa bao nhiêu kỳ, và mở luôn mẫu đơn?", "trace": [{}]}, "", card)
        assert [citation.article for citation in both.citations] == expected and "Điều 17" in both.answer


def test_a_failed_model_keeps_the_waiting_draft_on_the_page():
    session = uuid4()
    chat_api.chat_store.put_state(str(session), {"pending": {"id": "d1", "expires_at": "2026-11-27T09:15:00+07:00"}})
    result = chat_api.model_failed(asked("Quy chế nói gì?", session), "Model A gặp lỗi.")
    assert {"type": "pending_draft", "draft_id": "d1"}.items() <= result.model_dump(mode="json")["actions"][0].items()
    assert "bản nháp đang chờ" in result.answer


# student-qa / document-reader → personal-calendar (T-X-02, T-X-08)

@pytest.mark.parametrize("text, days", [
    ("Hạn nộp học phí đợt 1: từ 01/12/2026 đến 15/12/2026.", ["2026-12-01", "2026-12-15"]),
    ("Theo tệp bạn gửi, hạn nộp là ngày 5 tháng 1 năm 2027.", ["2027-01-05"]),
    ("Số hiệu 1234/QĐ-ĐHBK ngày 31/02/2026", []),  # not a date
    ("Mốc 12/2026 và 15/12 không đủ năm", []),
])
def test_dates_written_in_an_answer(text, days):
    assert [item["day"] for item in task_intents.mentioned_dates(text)] == days


def test_dates_stay_through_a_form_card_and_go_with_a_new_question():
    session = uuid4()
    agent = TaskAgent()
    topic = "Hạn nộp học phí kỳ này là khi nào?"
    agent.remember_advisory(asked(topic, session), reply("Hạn là 15/12/2026."), topic=topic)
    agent.remember_advisory(asked("Soạn email hỏi học phí", session), reply("Mẫu phù hợp: Hỏi về học phí."), topic=topic)
    assert chat_api.chat_store.get_state(str(session))["advisory_dates"][0]["day"] == "2026-12-15"
    agent.remember_advisory(asked("Điều kiện tốt nghiệp?", session), reply("Cần đủ tín chỉ."), topic="Điều kiện tốt nghiệp?")
    assert "advisory_dates" not in chat_api.chat_store.get_state(str(session))


def test_an_answer_about_the_attached_file_keeps_its_date():  # T-X-08
    session = uuid4()
    TaskAgent().remember_advisory(asked("Hạn nộp là khi nào?", session),
                                  reply("Theo tệp bạn gửi, hạn nộp hồ sơ là 20/12/2026."), topic="Hạn nộp là khi nào?")
    assert chat_api.chat_store.get_state(str(session))["advisory_dates"][0]["day"] == "2026-12-20"


# academic-registration → personal-calendar (T-X-05)

TABLE = [
    {"class_code": "700001", "course_code": "IT1110", "kind": "LT+BT",
     "meetings": [{"weekday": "T2", "session": "S", "periods": [1, 3], "weeks": [2, 3, 4, 5]},
                  {"weekday": "T5", "session": "C", "clock": ["12:30", "14:00"]}]},
    {"class_code": "700002", "course_code": "MI1114", "kind": "LT", "meetings": [{"weekday": "T3", "session": "S", "periods": [2, 4]}]},
    {"class_code": "700003", "course_code": "PH1110", "kind": "LT", "meetings": [{"weekday": "T4", "session": "S", "periods": [4, 6]}]},
]


def test_only_registered_classes_are_kept():
    state = {}
    results = [{"code": "700001", "status": "registered"}, {"code": "700002", "status": "already_registered"},
               {"code": "700003", "status": "full"}]
    selection = [{"class_code": row["class_code"], "course_code": row["course_code"]} for row in TABLE]
    task_registration.remember_registered(state, results, selection, TABLE)
    assert [row["class_code"] for row in state["last_registration"]] == ["700001", "700002"]


def test_reminder_for_the_classes_just_registered_uses_their_meetings():
    state = {}
    task_registration.remember_registered(state, [{"code": "700001", "status": "registered"}],
                                          [{"class_code": "700001", "course_code": "IT1110"}], TABLE)
    intent = Intent(action="calendar_add", events=[{"title": "Đi học"}])
    TaskAgent()._run_hooks("before_intent", intent, state, "Nhắc mình đi học các lớp này", "")
    events = intent.events
    assert [(e.title, e.weekdays, e.periods, e.start) for e in events] == [
        ("Học IT1110 LT+BT lớp 700001", [0], "1-3", None),
        ("Học IT1110 LT+BT lớp 700001", [3], None, datetime(2026, 1, 1, 12, 30).time()),
    ]
    assert events[0].event_kind == "class" and events[0].notes == "Tuần học: 2-5"
    # The end date is asked, as for every weekly event; nothing is guessed from the teaching weeks.
    _, missing = prepare_events(intent, "task", NOW, reject_past=True, require_repeat_until=True)
    assert missing


def test_a_meeting_outside_the_period_blocks_has_its_own_period_times():
    # Each period has its time (CTT table, owner 2026-12-08): "Tiết 2-4" is no longer left for the student.
    events = task_registration.registered_class_events([{**TABLE[1], "status": "registered"}])
    assert events[0].periods == "2-4" and events[0].start is None


def test_a_calendar_request_with_its_own_times_is_not_replaced():
    state = {"last_registration": [{**TABLE[0], "status": "registered"}]}
    intent = Intent(action="calendar_add", events=[{"title": "Học nhóm", "start": "19:00", "weekdays": [1]}])
    TaskAgent()._run_hooks("before_intent", intent, state, "Thêm lịch học nhóm cho các lớp này tối thứ 3", "")
    assert [e.title for e in intent.events] == ["Học nhóm"]
    intent = Intent(action="calendar_add", events=[{"title": "Họp lớp"}])
    TaskAgent()._run_hooks("before_intent", intent, state, "Nhắc mình họp lớp", "")
    assert [e.title for e in intent.events] == ["Họp lớp"]


def test_an_afternoon_period_block_is_counted_from_the_afternoon():
    """QLĐT numbers periods within the session: "T5 (C) Tiết 4-6" is tiết 10-12 of the day, not 09:30."""
    entry = {"class_code": "162559", "course_code": "EE6868", "kind": "LT+BT", "status": "registered",
             "meetings": [{"weekday": "T5", "session": "C", "periods": [4, 6]},
                          {"weekday": "T6", "session": "C", "periods": [7, 9]},
                          {"weekday": "T7", "session": "T", "periods": [1, 3]},   # no tiết 13-15
                          {"weekday": "T2", "session": "C", "periods": [1, 3], "clock": ["13:00", "15:30"]}]}
    events = task_registration.registered_class_events([entry])
    assert [(e.periods, e.start) for e in events] == [
        ("10-12", None), ("7-9", None), (None, None), (None, datetime(2026, 1, 1, 13, 0).time())]

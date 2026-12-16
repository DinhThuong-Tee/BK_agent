"""Handoffs between skills (skill_specs 5 and 7.0 step 10): what one skill just gave is used by the next request,
so the student does not repeat it. No model: intents are given by hand and the intent model's client is mocked."""
import json
from datetime import datetime
from unittest.mock import patch
from uuid import uuid4
from zoneinfo import ZoneInfo

import pytest

from app.core.chat import api as chat_api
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

def test_form_request_after_a_regulations_question_takes_its_procedure():
    session = uuid4()
    TaskAgent().remember_advisory(asked("Muốn bảo lưu thì cần giấy tờ gì?", session),
                                  reply("Theo quy chế, sinh viên nộp đơn xin nghỉ học tạm thời…"),
                                  topic="Muốn bảo lưu thì cần giấy tờ gì?")
    with patch.object(chat_api, "require_local_json"):
        response = chat_api.chat(asked("Soạn đơn luôn giúp mình", session), None)
    assert form_template(response) == "leave"
    assert "Muốn bảo lưu thì cần giấy tờ gì?" in response.answer
    # The card did not replace the topic: the next request still refers to the same question.
    assert chat_api.chat_store.get_state(str(session))["advisory_topic"] == "Muốn bảo lưu thì cần giấy tờ gì?"


def cited(article, title, source_id="qd-dao-tao"):
    return Citation(id=f"{source_id}#{article}", source=f"{source_id}.md", section=article, excerpt="Sinh viên được nghỉ…",
                    score=0.9, article=article, source_id=source_id, title=title, url="https://ctt.hust.edu.vn/qd")


def test_the_form_card_names_the_rule_the_answer_cited():
    session = uuid4()
    answer = reply("Theo quy chế, sinh viên nộp đơn xin nghỉ học tạm thời…")
    answer.citations = [cited("Điều 15", "Quy chế đào tạo"), cited("Điều 15", "Quy chế đào tạo"),
                        cited("Điều 16", "Quy chế đào tạo")]
    TaskAgent().remember_advisory(asked("Muốn bảo lưu thì cần giấy tờ gì?", session), answer,
                                  topic="Muốn bảo lưu thì cần giấy tờ gì?")
    with patch.object(chat_api, "require_local_json"):
        response = chat_api.chat(asked("Soạn đơn luôn giúp mình", session), None)
        assert "Căn cứ từ câu trả lời trước: Điều 15, Quy chế đào tạo; Điều 16, Quy chế đào tạo." in response.answer
        assert [c.article for c in response.citations] == ["Điều 15", "Điều 16"]  # one per article
        # The card kept the topic and its sources: asking again still names them.
        again = chat_api.chat(asked("Soạn đơn giúp mình", session), None)
        assert len(again.citations) == 2
        # A new regulations question without sources drops them; a named template never borrows them.
        TaskAgent().remember_advisory(asked("Điểm danh tính thế nào?", session), reply("Không có thông tin."),
                                      topic="Điểm danh tính thế nào?")
        assert "advisory_sources" not in chat_api.chat_store.get_state(str(session))
    named = form_routing.respond(Turn(question="Soạn đơn phúc tra", advisory_topic="Muốn bảo lưu?",
                                      advisory_sources=(cited("Điều 15", "Quy chế").model_dump(),)),
                                 form_routing.match(Turn(question="Soạn đơn phúc tra")))
    assert "Căn cứ" not in named.answer and named.citations == []


def test_form_request_without_an_earlier_question_lists_the_templates():
    with patch.object(chat_api, "require_local_json"):
        response = chat_api.chat(asked("Soạn đơn luôn giúp mình", uuid4()), None)
    assert form_template(response) is None


def test_a_named_template_wins_over_the_earlier_topic():
    found = form_routing.match(Turn(question="Soạn đơn phúc tra giúp mình", advisory_topic="Muốn bảo lưu thì sao?"))
    assert found.data["template_id"] == "grade_review"
    found = form_routing.match(Turn(question="Soạn đơn giúp mình", advisory_topic="Điểm danh có tính vào điểm không?"))
    assert found.data["template_id"] == ""  # the topic names no procedure: the card lists the templates


# student-qa / document-reader → personal-calendar (T-X-02, T-X-08)

@pytest.mark.parametrize("text, days", [
    ("Hạn nộp học phí đợt 1: từ 01/12/2026 đến 15/12/2026.", ["2026-12-01", "2026-12-15"]),
    ("Theo tệp bạn gửi, hạn nộp là ngày 5 tháng 1 năm 2027.", ["2027-01-05"]),
    ("Số hiệu 1234/QĐ-ĐHBK ngày 31/02/2026", []),  # not a date
    ("Mốc 12/2026 và 15/12 không đủ năm", []),
])
def test_dates_written_in_an_answer(text, days):
    assert [item["day"] for item in task_intents.mentioned_dates(text)] == days


def test_dates_of_a_regulations_answer_reach_the_intent_model():
    session = uuid4()
    agent = TaskAgent()
    agent.remember_advisory(asked("Hạn nộp học phí kỳ này là khi nào?", session),
                            reply("Hạn nộp học phí học kỳ 20261 là 15/12/2026 (Thông báo học phí)."),
                            topic="Hạn nộp học phí kỳ này là khi nào?")
    state = chat_api.chat_store.get_state(str(session))
    assert state["advisory_dates"] == [{"day": "2026-12-15", "text": "Hạn nộp học phí học kỳ 20261 là 15/12/2026 (Thông báo học phí)."}]
    with patch.object(task_intents, "OpenAI") as client:
        client.return_value.chat.completions.create.return_value.choices[0].message.content = '{"action":"advisory"}'
        task_intents.semantic_extract("Nhắc mình trước hạn 2 ngày", state, NOW)
        context = json.loads(client.return_value.chat.completions.create.call_args.kwargs["messages"][1]["content"])
    assert context["recent_dates"][0]["day"] == "2026-12-15"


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

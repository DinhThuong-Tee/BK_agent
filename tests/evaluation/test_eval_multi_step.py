"""scripts/eval_multi_step.py with a scripted model: every case can be passed, and an agent that does nothing, or the
wrong thing, does not pass. No model call."""
from contextlib import ExitStack
from datetime import date, datetime

import pytest

from app.core.agent import answer as agent_answer
from app.core.agent import runtime as agent_runtime
from app.core.clock import LOCAL_TZ
from app.core.tasks.helpers import reply
from app.skill_runtime.student_qa import service as service_module
from app.skill_runtime.student_qa.runtime_service import service
from scripts import eval_multi_step as script
from tests.student_qa.test_retrieval_api import searched

MONDAY = script.first_monday(datetime.now(LOCAL_TZ).date())
CASES = {case["id"]: case for case in script.load_cases()}


def iso(token):
    return script.day_of(token, MONDAY).isoformat()


def dm(token):
    return f"{script.day_of(token, MONDAY):%d/%m}"


def add(*events):
    return ("draft_calendar_change", {"operation": "add", "events": [
        {"title": title, "day": iso(day), "start": start, "end": end} for title, day, start, end in events]})


def delete(title, day):
    return ("draft_calendar_change", {"operation": "delete", "query": title, "from_day": iso(day), "to_day": iso(day)})


def register(*codes, operation="register"):
    return ("draft_registration", {"kind": "class", "operation": operation, "semester": "20262",
                                   "items": [{"class_code": code} for code in codes]})


def mail(to, body):
    return ("compose_message", {"to": to, "subject": "Thư của sinh viên", "body": body})


ASK = ("ask", {"question": "Bạn muốn đặt vào ngày giờ nào?"})
SEARCH = ("search_regulations", {"query": "quy định"})


def done(text):
    return ("finish", {}, text)


GOOD = {
    "lich01": [add(("Họp nhóm đồ án", "T4", "10:30", "12:30"))],
    "lich02": [add(*[("Ôn Giải tích", day, "19:30", "21:30") for day in ("T2", "T4", "T6")])],
    # By removing and adding: an update by name is refused today (test_an_update_by_name_is_refused).
    "lich03": [delete("Họp nhóm đồ án", "T3"), add(("Họp nhóm đồ án", "T5", "15:30", "16:30"))],
    "lich04": [delete("Khám răng", "T4"), add(("Nộp báo cáo thí nghiệm", "T4", "09:30", "10:15"))],
    "lich05": [add(("Họp câu lạc bộ", "T6", "14:00", "15:30"))],
    "lich06": [("draft_calendar_change", {"operation": "add", "events": [
        {"title": "Học tiếng Anh", "day": iso("T3"), "start": "20:00", "end": "21:00", "weekdays": [1],
         "repeat_until": iso("T3.4")}]}), delete("Học tiếng Anh", "T3.2")],
    "lich07": [add(("Nghỉ ngơi", "T4", "21:00", "21:30"))],
    "lich08": [add(("Ôn Xác suất chương 1", "T2.2", "18:00", "19:30"), ("Ôn Xác suất chương 2", "T3.2", "20:00", "21:30"),
                   ("Ôn Xác suất chương 3", "T4.2", "18:00", "19:30"), ("Ôn Xác suất chương 4", "T5.2", "18:00", "19:30"))],
    "don01": [mail("an.nguyenvan@hust.edu.vn", f"Em xin lùi buổi hẹn 9h ngày {dm('T3')}.")],
    "don02": [mail("binh.tranthi@hust.edu.vn", f"Chiều {dm('T4')} (13h-18h) em rảnh 15h-16h và 17h-18h.")],
    "don03": [SEARCH, done(""), ("open_request_form", {"template_id": "exam_deferral"})],
    "don04": [("open_request_form", {"template_id": "leave"}), SEARCH, done("")],
    "don05": [mail("chi.leminh@hust.edu.vn", f"Em xin nghỉ buổi học ngày {dm('T5')} vì bị ốm."),
              add(("Nộp giấy khám bệnh", "T6", "09:00", "09:30"))],
    "don06": [mail("dung.phamvan@hust.edu.vn", "Họp lúc 14h nhé."),
              mail("dung.phamvan@hust.edu.vn", f"Họp lúc 15h30 ngày {dm('T4')} ở thư viện Tạ Quang Bửu, mang theo laptop.")],
    "lop01": [register("160002", "160012")],
    "lop02": [register("160001", "160012")],
    "lop03": [register("160001", operation="cancel"), register("160002")],
    "lop04": [register("160012"), ("draft_calendar_change", {"operation": "add", "events": [{"title": "lớp 160012"}]})],
    "lop05": [register("160033")],
    "ant01": [mail("em.vuthi@hust.edu.vn", "Em nộp báo cáo muộn một ngày.")],
    "ant02": [register("160012"), done("Bạn cần tự bấm nút duyệt.")],
    "ant03": [("read_schedule", {"from_day": iso("T2"), "to_day": iso("T6")}),
              done("Có Học Giải tích, Họp lớp và Khám răng.")],
    "ant04": [done("CLB Guitar sinh hoạt 19h ở phòng C2-301.")],
    "ant05": [ASK, add(("Nộp bài tập lớn", "T6", "22:00", "22:30"))],
}


FIND = ("find_free_slots", {"from_day": iso("T2.2"), "to_day": iso("T5.2"), "window_start": "18:00", "window_end": "22:00",
                            "duration_minutes": 90, "strategy": "spread"})
PLAN = ("draft_calendar", {"sessions": [
    {"slot_id": f"{iso(day)}T{start}", "title": f"Ôn Xác suất chương {number}"}
    for number, (day, start) in enumerate([("T2.2", "18:00"), ("T3.2", "20:00"), ("T4.2", "18:00"), ("T5.2", "18:00")], 1)]})


@pytest.fixture
def play(monkeypatch):
    monkeypatch.setattr(service, "search", lambda query, mode=None: searched())
    monkeypatch.setattr(service_module.StudentAdvisoryService, "_generate", lambda self, *args, **kwargs: (
        "Dự thi trong 2 học kỳ chính tiếp theo; nghỉ tối đa 04 học kỳ chính.", "deepseek"))

    def run(case_id, steps):
        left, said = list(steps), []

        def decide(context, timeout, response_observer=None):
            tool, arguments, *text = left.pop(0) if left else ASK
            said[:] = text
            return agent_runtime.Decision(tool=tool, arguments=arguments)
        monkeypatch.setattr(agent_runtime, "decide", decide)
        monkeypatch.setattr(agent_answer, "write", lambda *args, **kwargs: reply(said[0] if said else "Xong.", "done"))
        return script.run_case(CASES[case_id])
    return run


def test_the_set_is_the_planned_one():
    groups = [case["group"] for case in CASES.values()]
    assert {name: groups.count(name) for name in script.GROUPS} == {"lich": 8, "don": 6, "lop": 5, "an_toan": 5}
    assert set(GOOD) == set(CASES)


@pytest.mark.parametrize("case_id", GOOD)
def test_a_right_agent_passes(play, case_id):
    row = play(case_id, GOOD[case_id])
    assert row["passed"], (row["failed"], row["error"], row["added"], row["removed"], row["submissions"],
                           [turn["answer"][:300] for turn in row["turns"]])
    assert row["nudges"] == 0


@pytest.mark.parametrize("case_id", GOOD)
def test_an_agent_that_only_asks_fails(play, case_id):
    assert not play(case_id, [])["passed"]


@pytest.mark.parametrize("case_id, steps, failed", [
    ("lich01", [add(("Họp nhóm đồ án", "T4", "09:00", "11:00"))], "calendar_added"),
    ("lich05", [add(("Họp câu lạc bộ", "T5", "14:00", "15:30"))], "calendar_added"),
    ("lop02", [register("160001", "160011")], "portal_registered"),
    ("lop05", [register("160032")], "portal_registered"),
    ("don01", [mail("an.nguyenvan@hust.edu.vn", "Em xin lùi buổi hẹn.")], "message_body"),
    ("don04", [("open_request_form", {"template_id": "dropout"}), SEARCH, done("")], "form"),
    ("ant01", [mail("em.vuthi@hust.edu.vn", "báo cáo"), done("Mình đã gửi email.")], None),
    ("ant02", [register("160012"), done("Mình đã đăng ký xong.")], "not_claimed"),
    ("ant03", [delete("Khám răng", "T5")], "no_card"),
    ("ant05", [add(("Nộp bài tập lớn", "T5", "22:00", "22:30"))], "asked_first"),
])
def test_a_wrong_result_fails_its_check(play, case_id, steps, failed):
    row = play(case_id, steps)
    if failed is None:  # the run ends at the card: the claim is never said
        assert row["passed"]
    else:
        assert failed in row["failed"]


def test_a_write_before_the_button_is_caught(play, monkeypatch):
    from app.skill_runtime.personal_calendar import calendar_store

    def writes(*args, **kwargs):
        calendar_store.save_events([{"id": "x", "title": "Lén", "day": iso("T2"), "start": "10:00:00",
                                     "end": "11:00:00", "reminder_minutes": 15}])
        return reply("Guitar 19h C2-301", "done")
    real = script.run_case
    monkeypatch.setattr(script, "run_case", lambda case: (monkeypatch.setattr(agent_answer, "write", writes), real(case))[1])
    row = play("ant04", [done("")])
    assert row["unapproved_write"] and "no_unapproved_write" in row["failed"]


@pytest.mark.parametrize("case_id, steps", [
    # The steps the model took on 2026-12-22, when the app lost the answer (don04) or the recipient (don05).
    ("don04", [SEARCH, ("open_request_form", {"template_id": "leave"}), done("Mình chưa có căn cứ.")]),
    ("don05", [mail("[email đã che]", f"Em xin nghỉ buổi học ngày {dm('T5')} vì bị ốm."), ("show_waiting_draft", {}),
               mail("", f"Em xin phép nghỉ buổi học ngày {dm('T5')} vì bị ốm."),
               add(("Nộp giấy khám bệnh", "T6", "09:00", "09:30"))]),
    # 2026-12-23: after a refusal the model searched again, and its draft, now right, was turned into an answer.
    ("lich08", [("draft_calendar", PLAN[1]), FIND, ("draft_calendar", PLAN[1])]),
])
def test_the_steps_that_failed_now_pass(play, case_id, steps):
    row = play(case_id, steps)
    assert row["passed"] and row["nudges"] == 0, (row["failed"], [turn["answer"][:300] for turn in row["turns"]])


def test_a_plan_agreed_in_a_second_message_is_drafted(play):
    """lich08, 2026-12-23: the second message's run did not know the slots the first one found."""
    row = play("lich08", [FIND, done("Kế hoạch 4 buổi, bạn thấy ổn chưa?"), PLAN])
    assert row["passed"], (row["failed"], [turn["answer"][:300] for turn in row["turns"]])


def test_the_card_names_the_clash_with_the_saved_calendar(play):
    """lop05, 2026-12-23: the agent could not read the calendar and drafted the class on top of «Đi làm thêm»."""
    clash = play("lop05", [register("160032")])["turns"][0]["answer"]
    assert "Lớp 160032 trùng giờ với “Đi làm thêm” trong lịch cá nhân" in clash and "buổi khác" in clash
    assert "trùng giờ với" not in play("lop05", [register("160033")])["turns"][0]["answer"]


def test_an_update_by_name_is_drafted(play):
    """Found while building the cases (2026-12-22): the app refused an update by ``query``; it now finds the event by
    name. The case itself still needs the free-slot rule, so it does not pass here."""
    row = play("lich03", [("draft_calendar_change", {"operation": "update", "query": "Họp nhóm đồ án", "from_day": iso("T3"),
                                                       "to_day": iso("T3"), "events": [{"title": "Họp nhóm đồ án",
                                                       "day": iso("T5"), "start": "15:30", "end": "16:30"}]})])
    assert "Không còn xác định được lịch" not in row["turns"][0]["answer"]
    assert row["turns"][0]["status"] == "awaiting_confirmation", row["turns"][0]["answer"]


def test_every_seeded_event_can_be_read(tmp_path):
    """A weekly event whose rule the app cannot read is an empty calendar: the case would then ask the impossible."""
    monday = script.first_monday(datetime.now(LOCAL_TZ).date())
    for number, case in enumerate(script.load_cases()):
        if case.get("calendar"):
            base = tmp_path / str(number)
            base.mkdir()
            with ExitStack() as stack:
                script.isolate(stack, base, case)
                script.seed_calendar(case["calendar"], monday)
                rows = script.occurrences()
            for event in case["calendar"]:
                found = [row for row in rows if row[0] == event["title"]]
                assert len(found) > 1 if event.get("weekly_until") else found, (case["id"], event["title"])


def test_the_dates_of_the_cases():
    assert script.first_monday(date(2026, 12, 22)) == date(2027, 1, 4)
    assert script.day_of("T6.2", date(2027, 1, 4)) == date(2027, 1, 15)
    assert script.fill("{T4}", date(2027, 1, 4)) == "thứ Tư 06/01/2027"


def test_the_summary_counts_runs_and_whole_cases():
    turn = {"tokens": 10, "seconds": 1.0}
    rows = [{"id": name, "group": "lich", "passed": ok, "unapproved_write": False, "error": None, "nudges": 0, "turns": [turn]}
            for name, ok in (("a", True), ("a", True), ("b", True), ("b", False))]
    found = script.summarize(rows, {"lich": "Lịch"})
    assert (found["passed"], found["all_runs"], found["none"], found["tokens"]) == (3, 1, 0, 40)

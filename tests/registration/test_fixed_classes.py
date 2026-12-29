"""Classes the student keeps before the app plans the rest («Chọn lớp cố định», 2026-12-24). No model, no browser."""
from unittest.mock import patch

from mcp_servers.services.academic_registration import plan_tool, timetable
from tests.registration.test_plan_wishes import AFTERNOON, MORNING, row, table


def rows():
    return table(row("100001", "AC1000", "2", MORNING), row("100002", "AC1000", "4", MORNING),
                 row("700001", "AC1000", "3", MORNING, kind="TN"), row("700002", "AC1000", "3", AFTERNOON, kind="TN"),
                 row("200001", "AC2000", "4", MORNING), row("200002", "AC2000", "3", MORNING))


def plan(found=None, **arguments):
    with patch.object(timetable, "load", return_value=(found or rows(), "tkb.xlsx")), \
         patch.object(timetable, "missing_term_note", return_value=None):
        return plan_tool.run({"course_codes": ["AC1000", "AC2000"], **arguments})


def codes(answer):
    return [{entry["class_code"] for entry in option} for option in answer["options"]]


def test_a_kept_main_class_leaves_the_lab_to_the_app():
    found = codes(plan(fixed_classes=["100002"]))
    assert found and all("100002" in option and "200001" not in option for option in found)  # 200001 clashes with it
    assert {code for option in found for code in option if code.startswith("7")} == {"700002"}  # 700001 clashes with 200002


def test_a_kept_lab_leaves_the_main_class_to_the_app():
    found = codes(plan(fixed_classes=["700001"]))
    assert found and all("700001" in option and "200001" in option and "100001" in option for option in found)


def test_the_kept_class_wins_over_the_wishes_and_a_full_class_and_says_so():
    answer = plan(fixed_classes=["100002"], wishes="nghỉ thứ 4")
    assert codes(answer) and all("100002" in option for option in codes(answer))
    assert any("100002 học vào khung bạn muốn tránh" in note for note in answer["notes"])
    full = table(row("100001", "AC1000", "2", MORNING), row("100002", "AC1000", "4", MORNING, taken="50"), row("200002", "AC2000", "3", MORNING))
    answer = plan(full, fixed_classes=["100002"])
    assert codes(answer) == [{"100002", "200002"}] and any("100002 đã đủ chỗ (50/50)" in note for note in answer["notes"])


def test_no_card_when_every_class_is_closed():
    """«Chọn lớp cố định» was offered with nothing to choose (IT3011 and IT3020 on the app, 2026-12-30)."""
    shut = table(row("100001", "AC1000", "2", MORNING), row("200001", "AC2000", "4", MORNING))
    for closed in shut:
        closed["status"] = "Kết thúc đăng ký"
    answer = plan(shut)
    assert answer["found"] is False and "card" not in answer and "đã kết thúc đăng ký hoặc bị hủy" in answer["text"]
    assert any("AC1000" in note for note in answer["notes"])
    assert "card" in plan(shut, fixed_classes=["100001"])  # planned from a card: it stays, to change the choice
    full = table(row("100001", "AC1000", "2", MORNING, taken="50"), row("200001", "AC2000", "4", MORNING, taken="50"))
    assert "card" in plan(full)  # a full class can still be kept: a seat may free up


def test_two_kept_classes_that_clash_are_named():
    answer = plan(fixed_classes=["100002", "200001"])
    assert not answer["found"] and answer["card"]["options"] == []
    assert any("Hai lớp bạn cố định trùng giờ nhau: 100002 (AC1000) và 200001 (AC2000)" in note for note in answer["notes"])


def test_several_ticks_of_one_group_mean_one_of_them_and_an_unknown_code_is_said():
    answer = plan(fixed_classes=["100001", "100002", "999999"])
    assert codes(answer) and all(len(option & {"100001", "100002"}) == 1 for option in codes(answer))
    assert any("Không thấy" in note and "999999" in note for note in answer["notes"])


def test_the_card_can_ask_again_and_the_list_separates_labs():
    answer = plan(fixed_classes=["100002"], wishes="nghỉ thứ 7", list_classes=True)
    assert (answer["card"]["course_codes"], answer["card"]["wishes"], answer["card"]["fixed_classes"]) == (
        ["AC1000", "AC2000"], "nghỉ thứ 7", ["100002"])
    first = answer["choices"][0]
    assert first["course_code"] == "AC1000" and {entry["class_code"]: entry["lab"] for entry in first["classes"]} == {
        "100001": False, "100002": False, "700001": True, "700002": True}
    assert "choices" not in plan()


def test_a_course_with_joined_and_split_classes_offers_both():
    found = table(row("300001", "MI2020", "2", MORNING, kind="LT"), row("300002", "MI2020", "3", MORNING, kind="BT"),
                  row("300003", "MI2020", "4", MORNING, kind="LT+BT"))
    answer = plan(found, course_codes=["MI2020"], fixed_classes=["300003"], list_classes=True)
    assert codes(answer) == [{"300003"}]  # MI2020 of 20262: its LT+BT classes were never offered
    assert [entry["class_code"] for entry in answer["choices"][0]["classes"]] == ["300002", "300003"]

"""plan_check.py: the table of a plan against the free slots, the days and the week's spare session; the wrong tables are
the ones a real model wrote on 2026-12-28."""
from datetime import date, datetime, timedelta

import pytest

from app.core.clock import LOCAL_TZ
from app.core.memory import context as memory_context
from app.skill_runtime.personal_calendar import plan_check, plan_rows
from skills import registry

NOW = datetime(2026, 12, 28, 8, 0, tzinfo=LOCAL_TZ)
LABELS = ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')
GOAL = 'Lập kế hoạch tự học Python trong 2 tuần, mỗi tối 1 tiếng'
EDIT = 'Bỏ các buổi thứ Sáu, dồn sang thứ Bảy'


def search(limit=60, weekdays=range(7)):
    days = [date(2026, 12, 28) + timedelta(days=offset) for offset in range(14)]
    return {'tool': 'mcp__calendar__find_free_slots', 'arguments': {'strategy': 'spread', 'max_minutes_per_day': limit},
            'result': {'slots': [{'day': day.isoformat(), 'start': '18:00', 'end': '19:00'} for day in days
                                 if day.weekday() in weekdays]}}


def row(offset, name='Python', clock='18:00–19:00', label=None):
    day = date(2026, 12, 28) + timedelta(days=offset)
    return f'| {label or LABELS[day.weekday()]} {day:%d/%m} | {clock} | {name} | bài {offset} | đúng 8/10 |'


def text(*rows, heading='## Kế hoạch học tập'):
    return '\n'.join([heading, '', '| Ngày | Giờ | Phần | Việc làm | Tự kiểm tra |', '|---|---|---|---|---|', *rows, '', 'Sửa gì không?'])


def week(start, spare=5):
    return [row(start + day, 'Dự phòng' if day == spare else 'Python') for day in range(6)]


@pytest.fixture
def before(monkeypatch):
    """The plan shown in the chat before this answer."""
    shown = {'text': ''}
    monkeypatch.setattr(memory_context, 'latest_plan', lambda: shown['text'])
    return shown


def check(answer, goal=GOAL, trace=None, earlier=(), skill=plan_check.study_plan):
    return skill(answer, goal, [search()] if trace is None else trace, list(earlier), NOW)


def test_a_right_plan_and_an_answer_without_one_have_no_problem(before):
    assert check(text(*week(0), *week(7))) == []
    assert check('Bạn muốn học phần nào trước?') == []
    assert check('## Kế hoạch học tập\n| Tuần | Mục tiêu |\n|---|---|\n| 1 | nền |') == []


def test_two_sessions_at_one_time(before):
    before['text'] = text(*week(0))
    wrong = check(text(*[row(day) for day in (0, 1, 2, 3, 5)], row(5, 'Dự phòng')), EDIT)
    assert len(wrong) == 1 and 'T7 02/01 có hai buổi trùng giờ' in wrong[0]


def test_a_day_over_its_limit_and_a_time_that_was_not_found(before):
    before['text'] = text(*week(0))
    wrong = ' '.join(check(text(*[row(day) for day in (0, 1, 2, 3, 5)], row(5, 'Dự phòng', '19:00–20:00')), EDIT))
    assert 'T7 02/01 xếp 120 phút, quá mức 60 phút' in wrong and '19:00 không nằm trong khoảng trống đã tìm (ngày đó có 18:00–19:00)' in wrong


def test_an_hour_the_student_named_is_theirs(before):
    before['text'] = text(*week(0))
    moved = text(*week(0)[:2], row(2, clock='21:00–22:00'), *week(0)[3:])
    assert check(moved, 'Chuyển buổi thứ Tư sang 21h', trace=[], earlier=[search()]) == []
    assert check(moved, 'Chuyển buổi thứ Tư sang 9 giờ tối', trace=[], earlier=[search()]) == []
    assert 'T4 30/12 21:00' in check(moved, 'Đổi buổi thứ Tư', trace=[], earlier=[search()])[0]


def test_a_search_of_one_weekday_does_not_make_the_shown_sessions_wrong(before):
    before['text'] = text(*week(0))
    assert check(text(*week(0)), 'Viết ngắn hơn', trace=[search(weekdays=[6])]) == []


def test_wrong_weekday_and_wrong_order(before):
    wrong = check(text(row(0, label='T3'), row(2), row(1), row(3), row(4), row(5, 'Dự phòng')))
    assert 'Cột Ngày sai thứ: «T3 28/12» phải là T2 28/12.' in wrong and any('thứ tự ngày giờ' in item for item in wrong)


@pytest.mark.parametrize('rows, said', [
    (week(0, spare=3), 'buổi dự phòng T5 31/12 đứng trước buổi học T7 02/01'),
    ([row(day) for day in range(5)], 'không có buổi dự phòng, trong khi còn trống T7 02/01 18:00'),
    ([row(day) for day in range(7)], 'không có buổi dự phòng: để khoảng cuối tuần'),
    ([*[row(day) for day in range(4)], row(4, 'Dự phòng'), row(5, 'Dự phòng')], 'có 2 buổi dự phòng'),
])
def test_one_spare_session_after_the_weeks_study_sessions(before, rows, said):
    wrong, = check(text(*rows))
    assert said in wrong


def test_a_short_last_week_without_room_needs_no_spare_session(before):
    short = search(weekdays=range(7))
    short['result']['slots'] = short['result']['slots'][:9]  # the second week has only Monday and Tuesday
    assert check(text(*week(0), row(7), row(8)), trace=[short]) == []


@pytest.mark.parametrize('said, wrong', [
    ('Tổng giờ học: **5 giờ** (không tính dự phòng).', False), ('Tổng 6 giờ kể cả dự phòng.', False), ('Tổng: 7 tiếng.', True), ('Tổng: 4 buổi học = 4 giờ, cộng 1 buổi dự phòng.', True), ('Tổng: 5 buổi học = 5 giờ.', False),
    ('Có 28 khoảng trống, tổng 28 giờ.', False), ('Tổng mỗi tuần 3 giờ.', False), ('- Tổng ôn: 1 giờ.', False),
    ('Tổng: 10 buổi × 0,5 giờ = 5 giờ.', False), ('Tổng: 10 buổi × 1,5 giờ = 15 giờ.', True), ('Tổng giờ trống 28 giờ.\n- Tổng 5 giờ học.', False), ('Tổng giờ trống 28 giờ, dùng 5.', False), ('Tổng cộng 20 giờ học.', True)])
def test_the_total_under_the_table_is_the_tables(before, said, wrong):
    problems = check(text(*week(0)) + '\n' + said)
    assert bool(problems) is wrong and (not wrong or 'bảng có 5 giờ học' in problems[0])


def test_a_spare_session_the_student_gave_up_or_placed_stays_so(before):
    none, midweek = text(*[row(day) for day in range(5)]), text(*week(0, spare=2))
    assert check(none, 'Lập kế hoạch 1 tuần, không cần dự phòng') == []
    before['text'] = none
    assert check(none, 'Đổi nội dung thứ Hai') == []
    before['text'] = midweek
    assert check(midweek, 'Đổi nội dung thứ Hai') == []


def test_a_lost_spare_session_may_be_said_plainly(before):
    before['text'] = text(*week(0))
    full = text(*[row(day) for day in range(7)])
    assert check(full, 'Thêm một buổi học vào Chủ nhật và thứ Bảy')
    assert check(full + '\nTuần này không còn buổi dự phòng.', 'Thêm một buổi học vào Chủ nhật và thứ Bảy') == []


def test_a_plan_written_as_one_table_a_week_is_whole_and_a_second_try_is_reported(before):
    parts = text(*week(0)) + '\n\n' + text(*week(7), heading='### Tuần 2')
    assert len(plan_rows.read(parts, NOW)) == 12 and check(parts) == []
    twice = text(*week(0, spare=2)) + '\n\nKhoan, viết lại.\n\n' + text(*week(0), heading='')
    assert check(twice) == ['Câu trả lời có hai bảng cho cùng những ngày: chỉ giữ một bảng, bảng đúng.']


def test_a_longer_day_the_student_asked_for_is_not_too_long(before):
    before['text'] = text(*week(0))
    longer = text(*week(0)[:5], row(5, clock='18:00–20:00'), row(6, 'Dự phòng'))
    found = {**search(), 'result': {'slots': [{**slot, 'end': '20:00'} for slot in search()['result']['slots']]}}
    assert check(longer, 'Thứ Bảy cho mình học hai tiếng', trace=[found]) == []
    assert 'xếp 120 phút' in check(longer, 'Đổi buổi thứ Bảy', trace=[found])[0]


def test_a_mock_exam_is_a_session_and_a_length_is_no_end(before):
    mock = [row(0, 'thi thử 1 đề'), *week(0)[1:]]
    assert check(text(*mock) + '\nTổng 5 giờ.') == [] and not any(item.exam for item in plan_rows.read(text(*mock), NOW))
    assert 'bảng có 5 giờ học' in check(text(*mock) + '\nTổng 4 giờ.')[0]
    lengths = text(*[line.replace('18:00–19:00', '18:00 (1h00)') for line in week(0)])
    assert check(lengths + '\nTổng 5 giờ.') == [] and plan_rows.read(lengths, NOW)[0].end == ''


def test_an_exam_plan_needs_no_spare_row_and_the_exam_is_no_session(before):
    head = '## Kế hoạch ôn thi\n| Ngày | Giờ | Môn | Nội dung cụ thể | Loại |\n|---|---|---|---|---|\n'
    rows = '| T2 28/12 | 18:00–19:00 | Vật lý | chương 1 | học mới |\n| T3 29/12 | 07:00–09:00 | Vật lý | Ngày thi | |\n'
    assert check(head + rows, skill=plan_check.exam_plan) == []
    assert 'T4 30/12 07:00' in check(head + rows + '| T4 30/12 | 07:00–08:00 | Giải tích | chương 1 | học mới |', skill=plan_check.exam_plan)[0]


def test_the_plan_skills_declare_their_check():
    assert registry.get('study-plan').answer_check is plan_check.study_plan
    assert registry.get('exam-planning').answer_check is plan_check.exam_plan

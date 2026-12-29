"""The app lays out a study plan's days and hours; the answer model names the sessions by number (study_plan/frame.py)."""
import re
from datetime import date, datetime, timedelta

import pytest

from app.core.clock import LOCAL_TZ
from app.core.memory import context as memory_context
from app.core.pii import redact_user_data
from app.skill_runtime.personal_calendar import plan_check, plan_rows
from app.skill_runtime.study_plan import edits, frame, layout

FIRST = date(2027, 1, 4)  # a Monday
NOW = datetime(2027, 1, 4, 9, tzinfo=LOCAL_TZ)
ALL_WEEK = tuple(range(7))


def search(days=14, weekdays=(), hours=(19,), busy=(), asked=None, first=FIRST):
    dates = [first + timedelta(n) for n in range(days)]
    slots = [{'slot_id': f'{day}T{hour:02d}:00', 'day': day.isoformat(), 'start': f'{hour:02d}:00', 'end': f'{hour + 1:02d}:00'}
             for day in dates if day.weekday() in (weekdays or ALL_WEEK) and f'{day:%d/%m}' not in busy for hour in hours]
    return {'tool': 'mcp__calendar__find_free_slots', 'result': {'slots': slots}, 'arguments': {
        'strategy': 'spread', 'from_day': dates[0].isoformat(), 'to_day': dates[-1].isoformat(), 'weekdays': list(weekdays),
        'duration_minutes': 60, 'max_minutes_per_day': 60 * len(hours), 'window_start': f'{min(hours):02d}:00:00',
        'window_end': f'{max(hours) + 1:02d}:00:00', **(asked or {})}}


def numbered(numbers, head='## Kế hoạch học tập\n\n', tail='\n\nBạn muốn sửa gì không?'):
    rows = '\n'.join(f'| {n} | Phần {n} | làm bài {n} | đúng {n}/20 |' for n in numbers)
    return f'{head}| Buổi | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n{rows}{tail}'


@pytest.fixture
def plan(monkeypatch):
    """The plan the chat shows, as the student read it: what the test puts in ``shown[0]``."""
    shown = ['']
    monkeypatch.setattr(memory_context, 'latest_plan', lambda: shown[0])
    return shown


def made(numbers=range(1, 11), **asked):
    text, wrong = frame.build('Lập kế hoạch', [search(**asked)], [], NOW).fill(numbered(numbers), True)
    assert wrong == []
    return text


def days(text, spare=False):
    return [plan_rows.day_label(row.day) for row in plan_rows.read(text, NOW) if row.spare == spare]


def edit(plan, line, trace=(), earlier=None, goal='sửa'):
    built = frame.build(goal, list(trace), [search()] if earlier is None else earlier, NOW)
    return built.fill(f'## Kế hoạch học tập\n\n{line}\n\nMình đã sửa.', True)


# --- a new plan

def test_a_new_plan_gets_its_days_spare_sessions_and_total(plan):
    text = made()
    assert days(text) == ['T2 04/01', 'T3 05/01', 'T4 06/01', 'T5 07/01', 'T6 08/01', 'T2 11/01', 'T3 12/01', 'T4 13/01', 'T5 14/01', 'T6 15/01']
    assert days(text, spare=True) == ['T7 09/01', 'T7 16/01']
    assert '**Tổng: 10 giờ học** (10 buổi × 60 phút), thêm 2 buổi dự phòng. Nghỉ CN mỗi tuần.' in text
    assert '| T2 04/01 | 19:00–20:00 | Phần 1 | làm bài 1 | đúng 1/20 |' in text and text.endswith('Bạn muốn sửa gì không?')
    assert plan_check.study_plan(text, 'x', [search()], [], NOW) == []


@pytest.mark.parametrize('weekdays, study, spare', [
    ((0,), 1, 0), ((0, 2), 1, 1), ((0, 2, 4), 2, 1), ((0, 1, 2, 3), 3, 1), ((0, 1, 2, 3, 4), 4, 1),
    ((0, 1, 2, 3, 4, 5), 4, 1), (ALL_WEEK, 5, 1)])
def test_each_week_has_one_spare_session_after_the_others(weekdays, study, spare):
    rows = layout.fresh(layout.latest([search(weekdays=weekdays)], NOW))
    for week in plan_rows.weeks(rows).values():
        assert [row.spare for row in week] == [False] * study + [True] * spare


@pytest.mark.parametrize('goal, study', [
    ('trong 3 tuần, tuần 3 buổi', ['T2', 'T4', 'T6']), ('mỗi tuần hai buổi', ['T2', 'T5']), ('3 buổi một tuần', ['T2', 'T4', 'T6']),
    ('1 tuần 4 buổi', ['T2', 'T4', 'T5', 'T6']), ('trong 4 tuần 6 buổi', ['T2', 'T3', 'T4', 'T5', 'T6']), ('1 buổi/tuần', ['T2'])])
def test_the_number_of_sessions_a_week_the_student_asks_for(plan, goal, study):
    rows = frame.build(goal, [search()], [], NOW).fill.keywords['new'].rows
    week = [row for row in rows if row.day < '2027-01-11']
    assert [plan_rows.day_label(row.day)[:2] for row in week if not row.spare] == study and week[-1].spare


def test_two_sessions_an_evening_and_a_week_already_begun():
    rows = layout.fresh(layout.latest([search(hours=(19, 20), first=date(2027, 1, 7), days=11)], NOW))
    assert len({row.key for row in rows}) == len(rows)
    assert all(week[-1].spare and sum(row.spare for row in week) == 1 for week in plan_rows.weeks(rows).values())


def test_two_searches_add_up_and_a_search_made_again_replaces_the_first():
    evenings, mornings = search(weekdays=(0, 2)), search(weekdays=(5,), hours=(8,))
    assert {row.start for row in layout.latest([evenings, mornings], NOW)} == {'19:00', '08:00'}
    assert {row.start for row in layout.latest([search(), search(hours=(6,))], NOW)} == {'06:00'}


def test_a_slot_already_past_is_no_session():
    assert layout.latest([search(days=1, hours=(8, 19))], NOW)[0].start == '19:00'


def test_fewer_sessions_and_one_on_a_day_still_free(plan):
    text, wrong = frame.build('x', [search()], [], NOW).fill(numbered([1, 3, 5, 'CN 17/01']), True)
    assert wrong == [] and days(text) == ['T2 04/01', 'T4 06/01', 'T6 08/01', 'CN 17/01']
    assert days(text, spare=True) == ['T7 09/01'] and 'Tuần 11/01–17/01 không còn buổi dự phòng.' in text


def test_the_student_wants_no_spare_session(plan):
    text, _ = frame.build('Lập kế hoạch, không cần buổi dự phòng', [search()], [], NOW).fill(numbered([1, 2]), True)
    assert 'không có buổi dự phòng' in text


def test_a_number_that_is_not_there_is_a_problem(plan):
    _, wrong = frame.build('x', [search()], [], NOW).fill(numbered([1, 99, 'sau']), True)
    assert wrong == ['Không có buổi 99: chỉ có buổi 1 tới 10.', 'Cột Buổi ghi «sau», không phải số buổi hay ngày.']


def test_the_models_own_total_and_spare_rows_go_and_the_heading_comes(plan):
    text = numbered([1, 2], head='', tail='\n| 3 | Dự phòng | bù | — |\n\n**Tổng: 99 giờ học**\n\nHết.')
    filled, wrong = frame.build('x', [search()], [], NOW).fill(text, True)
    assert wrong == [] and filled.startswith(frame.HEADING) and '99' not in filled and len(days(filled, spare=True)) == 1


@pytest.mark.parametrize('text', [
    'Bạn muốn học phần nào trước?',
    '## Kế hoạch học tập\n\n| Ngày | Giờ | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|---|\n| T2 04/01 | 19:00–20:00 | A | b | c |',
    '## Kế hoạch học tập\n\n| Tuần | Mục tiêu | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n| 1 | A | b | c |'])
def test_other_text_is_left_alone(plan, text):
    assert frame.build('x', [search()], [], NOW).fill(text, True) == (text, [])


def test_no_frame_without_a_plan_or_a_search(plan):
    assert frame.build('x', [], [search()], NOW) is None
    plan[0] = '## Kế hoạch ôn thi\n' + made().split('\n', 1)[1]
    assert frame.build('x', [], [search()], NOW) is None


# --- changing the plan shown

def test_a_weekday_moves_and_the_spare_session_makes_room(plan):
    plan[0] = made()
    text, wrong = edit(plan, 'Sửa: T6 → T7')
    assert wrong == [] and days(text)[4] == 'T7 09/01' and days(text)[9] == 'T7 16/01'
    assert days(text, spare=True) == ['CN 10/01', 'CN 17/01'] and 'Buổi dự phòng dời từ T7 sang CN.' in text
    assert '| T7 09/01 | 19:00–20:00 | Phần 5 | làm bài 5 | đúng 5/20 |' in text and 'Nghỉ T6 mỗi tuần.' in text
    assert plan_check.study_plan(text, 'Bỏ T6, dồn sang T7', [], [search()], NOW) == []


def test_a_week_without_room_says_it_lost_its_spare_session(plan):
    plan[0] = made()
    text, _ = edit(plan, 'Sửa: T6 → T7', earlier=[search(busy=('10/01',))])
    assert days(text, spare=True) == ['CN 17/01'] and 'Tuần 04/01–10/01 không còn buổi dự phòng.' in text


def test_a_later_session_leaves_the_spare_one_when_there_is_no_room_after_it(plan):
    plan[0] = made()
    row = '| Buổi | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n| CN 17/01 | Luyện đề | làm đề | 7/10 |'
    text, wrong = edit(plan, f'Sửa: nội dung\n\n{row}')
    assert wrong == [] and days(text)[-1] == 'CN 17/01' and days(text, spare=True) == ['T7 09/01', 'T7 16/01']
    assert plan_check.study_plan(text, 'Thêm buổi', [], [search()], NOW) == []


@pytest.mark.parametrize('line', ['Sửa: tất cả → 06:00', 'Sửa: 1-10 → 06:00'])
def test_all_sessions_to_another_hour_take_the_spare_ones_along(plan, line):
    row = '| Buổi | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n| CN 17/01 | Đề | làm | 7/10 |'
    plan[0] = made()
    plan[0], _ = edit(plan, f'Sửa: nội dung\n\n{row}')  # its spare session stands before the last one
    line = line.replace('10', '11')
    text, wrong = edit(plan, line, trace=[search(hours=(6,))])
    assert wrong == [] and days(text, spare=True) == ['T7 09/01', 'T7 16/01'] and '19:00' not in text
    assert plan_check.study_plan(text, 'Chuyển hết sang 6 giờ sáng', [search(hours=(6,))], [search()], NOW) == []


def test_new_contents_for_some_sessions_keep_the_rest(plan):
    plan[0] = made()
    text, wrong = edit(plan, 'Sửa: nội dung\n\n| Buổi | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n| 3 | Hàm | viết 5 hàm | — |')
    assert wrong == [] and '| T4 06/01 | 19:00–20:00 | Hàm | viết 5 hàm | đúng 3/20 |' in text
    assert days(text) == days(plan[0]) and 'làm bài 4' in text


def test_rows_without_the_edit_line_change_the_plan_and_are_not_the_whole_of_it(plan):
    plan[0] = made()
    text, wrong = frame.build('x', [], [search()], NOW).fill(numbered(['CN 17/01']), True)
    assert wrong == [] and days(text) == [*days(plan[0]), 'CN 17/01'] and 'Phần CN 17/01' in text


def test_a_session_more_needs_its_contents(plan):
    plan[0] = made()
    row = '| Buổi | Phần | Việc làm | Tự kiểm tra |\n|---|---|---|---|\n| CN 10/01 | Thêm | ôn | đạt |'
    text, wrong = edit(plan, f'Sửa: dự phòng tuần 1 → bỏ\n\n{row}')
    assert wrong == [] and '| CN 10/01 | 19:00–20:00 | Thêm | ôn | đạt |' in text and days(text, spare=True) == ['T7 16/01']


def test_both_plans_only_when_the_search_asks_for_other_hours(plan):
    plan[0] = made()
    names = lambda *trace: set(frame.build('x', list(trace), [], NOW).data)
    assert names() == names(search()) == names(search(weekdays=(6,))) == {'plan_now'}
    assert names(search(hours=(6,))) == {'plan_now', 'plan_frame'}
    text, _ = frame.build('x', [search(hours=(6,))], [], NOW).fill(numbered([1, 2]), True)
    assert '| T2 11/01' not in text and '06:00–07:00' in text


def test_a_plan_that_is_over_gives_way_to_a_new_one(plan):
    plan[0] = made()
    later = datetime(2027, 2, 1, 9, tzinfo=LOCAL_TZ)
    built = frame.build('x', [search(first=date(2027, 2, 1))], [], later)
    assert set(built.data) == {'plan_frame'}


STUDY = {n: plan_rows.PlanRow((FIRST + timedelta(d)).isoformat(), '19:00', '', False, end='20:00')
         for n, d in enumerate((0, 1, 2, 3, 4, 7, 8), 1)}
WEEKS = [(2027, 1), (2027, 2)]


@pytest.mark.parametrize('line, moved', [
    ('T6 → T7', {5: 'T7 09/01 19:00'}),
    ('thứ Sáu sang thứ Bảy', {5: 'T7 09/01 19:00'}),
    ('bỏ T6, dồn sang T7', {5: 'T7 09/01 19:00'}),
    ('4 → CN 10/01 20:00', {4: 'CN 10/01 20:00'}),
    ('4, 5 → CN', {4: 'CN 10/01 19:00', 5: 'CN 10/01 19:00'}),
    ('1-2 → 06:00', {1: 'T2 04/01 06:00', 2: 'T3 05/01 06:00'}),
    ('T2 tuần 2 → T4', {6: 'T4 13/01 19:00'}),
    ('3 → T6; 5 → T4', {3: 'T6 08/01 19:00', 5: 'T4 06/01 19:00'}),
    ('05/01 → 21h', {2: 'T3 05/01 21:00'}),
    ('5 → bỏ', {5: None}),
    ('bỏ 6; 7 → không học', {6: None, 7: None}),
    ('nội dung', {}),
])
def test_the_edit_line(line, moved):
    done = edits.apply(line, STUDY, [], WEEKS, NOW)
    named = {n: f'{plan_rows.day_label(row.day)} {row.start}' for n, row in done.study.items()}
    before = {n: f'{plan_rows.day_label(row.day)} {row.start}' for n, row in STUDY.items()}
    assert done.problems == [] and {n: named.get(n) for n in STUDY if named.get(n) != before[n]} == moved


@pytest.mark.parametrize('line, said', [('4 → T2 10/01', 'CN 10/01'), ('4 → đâu đó', 'không đọc được'), ('99 → T7', 'không có buổi nào')])
def test_an_edit_line_that_cannot_be_followed(line, said):
    done = edits.apply(line, STUDY, [], WEEKS, NOW)
    assert done.study == STUDY and len(done.problems) == 1 and said in done.problems[0]


def test_days_gone_by_and_days_past_the_plan_stay():
    now = datetime(2027, 1, 7, 9, tzinfo=LOCAL_TZ)
    assert [n for n, row in edits.apply('tất cả → 06:00', STUDY, [], WEEKS, now).study.items() if row.start == '19:00'] == [1, 2, 3]
    spare = plan_rows.PlanRow('2027-01-12', '19:00', 'Dự phòng', True, end='20:00')
    assert edits.apply('dự phòng → CN', {}, [spare], WEEKS, NOW, {'2027-01-12'}).spares == [spare]


# --- while it is written

@pytest.mark.parametrize('shown, text', [
    (False, numbered(range(1, 11), tail='\n\n**Tổng: 9 giờ học**\n\nBạn muốn sửa gì không?')),
    (True, '## Kế hoạch học tập\n\nSửa: T6 → T7; 4 → CN\n\nMình đã chuyển.'),
    (True, numbered([2, 3, 'CN 17/01'])),
    (True, numbered([2, 3], head='## Kế hoạch học tập\n\nSửa: nội dung\n\n'))])
def test_every_part_of_a_growing_answer_can_be_shown(plan, shown, text):
    plan[0] = made() if shown else ''
    built = frame.build('x', [] if shown else [search()], [search()], NOW)
    whole, _ = built.fill(text, True)
    for cut in range(len(text) + 1):
        part, _ = built.fill(text[:cut], False)
        assert 'Buổi |' not in part and not re.search(r'^\| \d+ \|', part, re.M) and 'Sửa:' not in part and 'Tổng: 9' not in part
        assert len(days(part)) <= len(days(whole))
    assert built.fill(text + '\n', False)[0].strip() == whole


def test_the_heading_and_the_data_survive_the_way_to_the_model(plan):
    assert frame.HEADING in memory_context.PLAN_HEADINGS
    plan[0] = made()
    data = frame.build('x', [search(hours=(6,))], [], NOW).data
    assert redact_user_data(data) == data

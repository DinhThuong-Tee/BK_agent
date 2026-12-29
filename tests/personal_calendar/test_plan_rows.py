"""A draft of the plan the chat just showed (plan_rows.py): every session is called what its row says, and the card says
how many sessions are left, whatever the model copied (2026-12-28: 14 of 20 sessions, all «Tự học Python»)."""
from datetime import date, datetime, timedelta

import pytest

from app import chat_store
from app.core.clock import LOCAL_TZ
from app.core.memory import context as memory_context
from app.core.skills.api import ToolContext, ToolRetry
from app.skill_runtime.personal_calendar import agent_data, plan_rows
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools

NOW = datetime(2026, 12, 28, 8, 0, tzinfo=LOCAL_TZ)
LABELS = ('T2', 'T3', 'T4', 'T5', 'T6', 'T7', 'CN')


def plan(weeks=4):
    """T2–T6 study, T7 spare, CN off, from 28/12."""
    lines = ['## Kế hoạch học tập', '', '| Ngày | Giờ | Phần | Việc làm | Tự kiểm tra |', '|---|---|---|---|---|']
    for offset in range(weeks * 7):
        day = NOW.date() + timedelta(days=offset)
        if day.weekday() < 5:
            lines.append(f'| {LABELS[day.weekday()]} {day:%d/%m} | 18:00–19:00 | Phần {offset} | bài {offset} | đúng 8/10 bài |')
        elif day.weekday() == 5:
            lines.append(f'| T7 {day:%d/%m} | 18:00–19:00 | Dự phòng | bù buổi lỡ hoặc phần còn yếu | — |')
    return '\n'.join(lines + ['', 'Tổng: 20 giờ. Bạn muốn sửa gì không?'])


@pytest.fixture
def drafting(monkeypatch):
    monkeypatch.setattr(agent_data, 'schedule_snapshot', lambda args: [])
    monkeypatch.setattr(memory_context, 'latest_plan', lambda just_shown=False: plan())
    context = ToolContext(now=NOW, scratch={}, goal='Ổn rồi, lập bản nháp lịch cho kế hoạch này giúp mình')
    calendar_tools.find_free_slots(calendar_tools.FreeSlots(
        from_day='2026-12-28', to_day='2027-01-24', duration_minutes=60, window_start='18:00', window_end='22:00',
        strategy='spread', max_minutes_per_day=60), context)
    return context


def study_ids(count=20):
    return [f'{row.day}T{row.start}' for row in plan_rows.read(plan(), NOW) if not row.spare][:count]


def draft(context, **arguments):
    return calendar_tools.draft_calendar(calendar_tools.CalendarDraft(**arguments), context)


def test_the_rows_cross_the_new_year_and_mark_the_spare_sessions():
    rows = plan_rows.read(plan(), NOW)
    assert len(rows) == 24 and sum(row.spare for row in rows) == 4
    assert (rows[0].key, rows[-1].key) == (('2026-12-28', '18:00'), ('2027-01-23', '18:00'))
    assert rows[0].title == 'Phần 0 – bài 0'


def test_an_exam_plan_row_names_its_kind():
    text = '| Ngày | Giờ | Môn | Nội dung cụ thể | Loại |\n|---|---|---|---|---|\n| **T2 04/01** | 7h30-9h | Vật lý | chương 1 | ôn lại |'
    row, = plan_rows.read(text, NOW)
    assert row.key == ('2027-01-04', '07:30') and row.title == 'Vật lý – chương 1 (ôn lại)'


def test_a_table_the_model_wrote_again_below_replaces_the_first():
    head = '| Ngày | Giờ | Phần | Việc làm |\n|---|---|---|---|\n'
    text = (head + '| T7 02/01 | 18:00–19:00 | Sai | x |\n\nKhoan, bảng trên lệch.\n\n' + head
            + '| T7 02/01 | 18:00–19:00 | Dự phòng | bù |\n| T7 02/01 | 18:00–19:00 | Ôn tuần 1 | chữa bài sai |\n\n| Môn | Giờ |\n|---|---|\n| Python | 20 |')
    row, = plan_rows.read(text, NOW)
    assert row.title == 'Ôn tuần 1 – chữa bài sai' and not row.spare


@pytest.mark.parametrize('text', ['', 'Không có bảng', '| Tuần | Mục tiêu |\n|---|---|\n| 1 | nền |',
                                  '| Ngày | Giờ |\n|---|---|\n| T2 31/02 | 18:00 |\n| T3 | tối |'])
def test_a_text_without_dated_rows_has_none(text):
    assert plan_rows.read(text, NOW) == []


def test_one_common_name_becomes_the_name_of_each_row_and_the_card_says_what_is_left(drafting):
    made = draft(drafting, slot_ids=study_ids(10), title='Tự học Python')
    titles = [event.title for event in made.intent.events]
    assert titles[0] == 'Phần 0 – bài 0' and len(set(titles)) == 10
    note = drafting.scratch[plan_rows.NOTE]
    assert 'có 20 buổi' in note and 'có 10 buổi (28/12–08/01)' in note and 'Còn 10 buổi (11/01–22/01)' in note


def test_the_exam_itself_is_not_a_session_left_to_draft():
    text = ('| Ngày | Giờ | Môn | Nội dung cụ thể | Loại |\n|---|---|---|---|---|\n| T2 28/12 | 19:00–20:30 | Vật lý | chương 1 | học mới |\n'
            '| T3 29/12 | 19:00–20:30 | Vật lý | 1 đề | luyện đề |\n| T4 30/12 | 07:00–09:00 | Vật lý | Thi | |')
    rows = plan_rows.read(text, NOW)
    assert 'Kế hoạch có 2 buổi' in plan_rows.left_note(rows, {'a': rows[0]}) and plan_rows.left_note(rows, {'a': rows[0], 'b': rows[1]}) == ''


def test_the_last_draft_of_a_plan_leaves_nothing_to_say(drafting):
    draft(drafting, slot_ids=study_ids(10), title='x')
    draft(drafting, slot_ids=study_ids()[10:], title='x')
    assert plan_rows.NOTE not in drafting.scratch


def test_names_the_model_gave_each_session_stay(drafting):
    first, second = study_ids(2)
    made = draft(drafting, sessions=[{'slot_id': first, 'title': 'A'}, {'slot_id': second, 'title': 'B'}])
    assert [event.title for event in made.intent.events] == ['A', 'B']


def test_a_name_the_student_chose_stays(drafting):
    context = ToolContext(now=NOW, scratch=drafting.scratch, goal='Lập nháp đi, đặt tên chung là Tự học Python')
    made = draft(context, slot_ids=study_ids(3), title='Tự học Python')
    assert {event.title for event in made.intent.events} == {'Tự học Python'}


def test_other_events_on_hours_of_the_plan_keep_their_name(drafting):
    # The search for appointments (earliest) has its own ids; a slot outside the table is not this plan either.
    drafting.scratch['slots'] = {f'id{n}': {'slot_id': f'id{n}', 'day': day, 'start': '18:00', 'end': '19:00'}
                                 for n, day in enumerate(('2026-12-28', '2026-12-29'))}
    made = draft(drafting, slot_ids=['id0', 'id1'], title='Tập gym')
    assert {event.title for event in made.intent.events} == {'Tập gym'} and plan_rows.NOTE not in drafting.scratch


def test_a_draft_over_the_limit_is_told_the_whole_weeks_to_start_with(drafting):
    with pytest.raises(ToolRetry, match=r'20 buổi.*thành 2 bản.*đúng 10 buổi sớm nhất \(hết tuần, tới slot_id 2027-01-08T18:00\)'):
        draft(drafting, slot_ids=study_ids(), title='x')


@pytest.mark.parametrize('per_week, parts', [([5, 5, 5, 5], [10, 10]), ([20], [14, 6]), ([3, 14, 2], [3, 14, 2]), ([7, 7], [14])])
def test_drafts_are_split_at_weeks(per_week, parts):
    slots = [{'day': (date(2026, 12, 28) + timedelta(weeks=week)).isoformat()} for week, count in enumerate(per_week)
             for _ in range(count)]
    assert plan_rows.by_weeks(slots, 14) == parts


def test_the_latest_plan_of_the_conversation_is_read_whole(monkeypatch):
    long_plan = '## Kế hoạch học tập\n' + 'x' * (memory_context.PLAN_CHARS + 500)
    rows = [(1, 'assistant', '## Kế hoạch học tập\ncũ'), (2, 'user', 'sửa'), (3, 'assistant', long_plan), (4, 'user', '## Kế hoạch học tập')]
    monkeypatch.setattr(chat_store, 'summary', lambda session: None)
    monkeypatch.setattr(chat_store, 'messages_since', lambda session, upto: rows)
    assert memory_context.latest_plan() == ''  # no conversation this turn
    token = memory_context.turn_session.set('s')
    try:
        assert memory_context.latest_plan() == long_plan == memory_context.latest_plan(just_shown=True)
        rows.append((5, 'assistant', 'Bảng lịch tổng hợp'))
        assert memory_context.latest_plan() == long_plan and memory_context.latest_plan(just_shown=True) == ''
    finally:
        memory_context.turn_session.reset(token)


# --- a draft has only the sessions the student saw in the plan

def test_a_plan_changed_in_the_draft_is_shown_first(drafting, monkeypatch):
    with pytest.raises(ToolRetry, match='CN 03/01 18:00'):
        draft(drafting, sessions=[{'slot_id': name, 'title': 'x'} for name in [*study_ids(5), '2027-01-03T18:00']])
    events = [{'title': 'x', 'day': name[:10], 'start': name[11:]} for name in [*study_ids(4), '2027-01-10T20:00']]
    change = lambda chosen: calendar_tools.draft_calendar_change(calendar_tools.CalendarChange(operation='add', events=chosen))
    with pytest.raises(ToolRetry, match='CN 10/01 20:00'):
        change(events)
    assert change(events[:4]).intent and change(events[3:]).intent  # the plan itself, and other events
    monkeypatch.setattr(memory_context, 'latest_plan', lambda just_shown=False: '' if just_shown else plan())
    assert change(events).intent  # a change of the draft shown after the plan

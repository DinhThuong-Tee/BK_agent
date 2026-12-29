"""The exam plan (skills/exam_planning/SKILL.md): find_free_slots strategy=spread, draft_calendar with one title per
session, and the skill's own example, checked against its rules and the code it describes."""
import re
from datetime import date, datetime, timedelta

import pytest

from app.core.clock import LOCAL_TZ
from app.core.skills.api import ToolContext, ToolRetry
from app.skill_runtime.personal_calendar import agent_data
from app.skill_runtime.personal_calendar import agent_tools as calendar_tools
from mcp_servers.services.personal_calendar import free_time
from skills import registry

NOW = datetime(2027, 1, 4, 8, 0, tzinfo=LOCAL_TZ)


def search(**changes):
    return calendar_tools.FreeSlots(**{'from_day': '2027-01-04', 'to_day': '2027-01-17', 'duration_minutes': 90,
                                       'window_start': '19:00', 'window_end': '22:00', 'strategy': 'spread',
                                       'max_minutes_per_day': 180, **changes})


def event(day, start, end):
    return {'id': day, 'title': 'Họp', 'start': f'{day}T{start}:00+07:00', 'end': f'{day}T{end}:00+07:00'}


MEETINGS = [event('2027-01-06', '19:00', '22:00'), event('2027-01-13', '19:00', '22:00')]


@pytest.fixture
def calendar(monkeypatch):
    """The busy intervals the tools read, and the ranges they asked for."""
    busy, reads = list(MEETINGS), []

    def snapshot(args):
        reads.append((str(args.from_day), str(args.to_day)))
        return busy
    monkeypatch.setattr(agent_data, 'schedule_snapshot', snapshot)
    return busy, reads


def searched(**changes):
    context = ToolContext(now=NOW, scratch={})
    return calendar_tools.find_free_slots(search(**changes), context), context


# --- strategy ---------------------------------------------------------------------------------------------------------
def test_earliest_is_the_default_and_its_result_has_no_new_key(calendar):
    plain = {'from_day': '2027-01-04', 'to_day': '2027-01-05', 'duration_minutes': 60}
    default = calendar_tools.FreeSlots(**plain)
    assert default.strategy == 'earliest'
    result = calendar_tools.find_free_slots(default, ToolContext(now=NOW, scratch={}))
    assert set(result) == {'slots', 'coverage'} and len(result['slots'][0]['slot_id']) == 36
    assert result['slots'][0]['start'] == '08:30'  # after now, the first time that fits


def test_spread_spaces_a_days_sessions_within_the_daily_limit():
    args = search(to_day='2027-01-05', window_start='08:00', duration_minutes=60, max_minutes_per_day=180)
    slots, minutes = free_time.spread_slots(args, [], NOW - timedelta(days=1))
    assert [slot['start'] for slot in slots] == ['08:00', '14:00', '21:00'] * 2
    assert minutes == 360


def test_spread_covers_the_longest_range_and_counts_what_it_does_not_show():
    args = search(to_day='2027-02-03', window_start='08:00', duration_minutes=60, max_minutes_per_day=240)
    slots, minutes = free_time.spread_slots(args, [], NOW - timedelta(days=1))
    per_day = {day: [s for s in slots if s['day'] == day] for day in {s['day'] for s in slots}}
    assert len(per_day) == 31 and {len(found) for found in per_day.values()} == {2}
    assert len(slots) == free_time.MAX_SPREAD_SLOTS and minutes == 31 * 240


def test_spread_slots_never_overlap_each_other_or_the_calendar():
    busy = [event('2027-01-04', '09:15', '10:05'), event('2027-01-04', '13:00', '17:20')]
    slots, _ = free_time.spread_slots(search(to_day='2027-01-04', window_start='08:00', max_minutes_per_day=None),
                                           busy, NOW - timedelta(days=1))
    taken = sorted([(s['start'], s['end']) for s in slots] + [('09:15', '10:05'), ('13:00', '17:20')])
    assert slots and all(left[1] <= right[0] for left, right in zip(taken, taken[1:]))


@pytest.mark.parametrize('changes', [{'strategy': 'earliest'}, {'max_minutes_per_day': 60}, {'strategy': 'latest'}])
def test_bad_limits_are_refused(changes):
    with pytest.raises(ValueError):
        search(**changes)


def test_the_shown_slots_name_their_weekday(calendar):
    result, _ = searched()
    shown = free_time.render_slots(result)
    assert '| T2 2027-01-04 | 19:00 |' in shown and '| CN 2027-01-10 | 19:00 |' in shown


# --- draft_calendar ---------------------------------------------------------------------------------------------------
def test_each_session_has_its_own_title_and_description(calendar):
    result, context = searched()
    first, second, third = (slot['slot_id'] for slot in result['slots'][:3])
    draft = calendar_tools.draft_calendar(calendar_tools.CalendarDraft(title='Ôn thi', sessions=[
        {'slot_id': first, 'title': 'Giải tích – chương 1 (học mới)', 'description': 'Làm 10 bài tập'},
        {'slot_id': second, 'title': 'Vật lý – chương 2 (ôn lại)'}, {'slot_id': third}]), context)
    assert [(item.title, item.notes) for item in draft.intent.events] == [
        ('Giải tích – chương 1 (học mới)', 'Làm 10 bài tập'), ('Vật lý – chương 2 (ôn lại)', ''), ('Ôn thi', '')]


def test_one_common_title_still_names_every_session(calendar):
    result, context = searched()
    ids = [slot['slot_id'] for slot in result['slots'][:3]]
    draft = calendar_tools.draft_calendar(calendar_tools.CalendarDraft(title='Ôn thi', slot_ids=ids), context)
    assert [item.title for item in draft.intent.events] == ['Ôn thi'] * 3


@pytest.mark.parametrize('arguments', [
    {'slot_id': 'a'}, {'slot_ids': ['a', 'b'], 'title': ' '}, {'title': 'Ôn thi'},
    {'sessions': [{'slot_id': 'a', 'title': 'x'}, {'slot_id': 'b'}]},
])
def test_a_session_without_any_title_or_slot_is_refused(arguments):
    with pytest.raises(ValueError):
        calendar_tools.CalendarDraft(**arguments)


def test_too_many_sessions_say_the_limit_and_how_many_drafts(calendar):
    result, context = searched()
    ids = [slot['slot_id'] for slot in result['slots']]
    limit = calendar_tools.MAX_SESSIONS
    with pytest.raises(ToolRetry, match=rf'tối đa {limit} buổi, lời gọi này có {limit + 1} buổi.*thành 2 bản'):
        calendar_tools.draft_calendar(calendar_tools.CalendarDraft(title='x', slot_ids=ids[:limit + 1]), context)
    draft = calendar_tools.draft_calendar(calendar_tools.CalendarDraft(title='x', slot_ids=ids[:limit]), context)
    assert len(draft.intent.events) == limit


def test_the_calendar_is_read_once_before_the_draft_and_a_change_stops_it(calendar):
    busy, reads = calendar
    result, context = searched()
    args = calendar_tools.CalendarDraft(title='x', slot_ids=[slot['slot_id'] for slot in result['slots'][:6]])
    reads.clear()
    calendar_tools.draft_calendar(args, context)
    assert reads == [(result['slots'][0]['day'], result['slots'][5]['day'])]
    busy.append(event(result['slots'][5]['day'], '20:00', '22:00'))
    with pytest.raises(calendar_tools.ToolStop):
        calendar_tools.draft_calendar(args, context)


# --- the skill --------------------------------------------------------------------------------------------------------
def test_the_description_is_one_short_sentence_and_the_page_shows_the_vietnamese_name():
    entry, skill = registry.ENTRIES['exam-planning'], registry.get('exam-planning')
    assert entry['name'] == 'exam-planning' and skill.name == 'Kế hoạch ôn thi'
    assert len(entry['description']) < 200 and '\n' not in entry['description']


def example():
    """The example's plan rows as (start, subject, content, kind), and its draft titles as (slot_id, title) per draft."""
    text = registry.skill_document('exam-planning').split('## Ví dụ')[1]
    rows = [(datetime(2027, int(month), int(day), int(hour), int(minute)), subject, content, kind)
            for day, month, hour, minute, subject, content, kind in re.findall(
                r'^\| \w+ (\d\d)/(\d\d) \| (\d\d):(\d\d)–[\d:]+ \| (.+?) \| (.+?) \| (.+?) \|$', text, re.M)]
    drafts = [re.findall(r'^- `(\S+)` (.+)$', part, re.M) for part in text.split('\nBản ')[1:]]
    return rows, drafts


def test_the_example_fits_what_the_tools_give(calendar):
    result, context = searched()
    assert result['usable_minutes'] == 2160
    rows, drafts = example()
    assert len(rows) == 15 and [len(draft) for draft in drafts] == [8, 7]
    assert [item for draft in drafts for item in draft] == [
        (f'{start:%Y-%m-%dT%H:%M}', f'{subject} – {content} ({kind})') for start, subject, content, kind in rows]
    for draft in drafts:
        sessions = [{'slot_id': slot_id, 'title': title} for slot_id, title in draft]
        made = calendar_tools.draft_calendar(calendar_tools.CalendarDraft(sessions=sessions), context)
        assert [item.title for item in made.intent.events] == [title for _, title in draft]


def test_the_example_keeps_the_skills_rules():
    rows, _ = example()
    exams = {'Xác suất': date(2027, 1, 12), 'Vật lý': date(2027, 1, 15), 'Giải tích': date(2027, 1, 18)}
    days = {}
    for start, subject, _, kind in rows:
        days.setdefault(start.date(), []).append((subject, kind))
        assert start.date() < exams[subject]
    assert all(len(found) <= 2 for found in days.values())  # 3 hours a day
    for subject, exam in exams.items():
        assert any(kind == 'tổng ôn' and 1 <= (exam - start.date()).days <= 3 for start, name, _, kind in rows if name == subject)
        assert days[exam - timedelta(days=1)] == [(subject, 'ôn lại')]
    for index in range(len(rows) - 2):
        day, subjects = rows[index][0].date(), {row[1] for row in rows[index:index + 3]}
        assert len(subjects) > 1 or sum(exam > day for exam in exams.values()) == 1  # one exam left

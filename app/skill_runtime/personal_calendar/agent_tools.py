"""The calendar's agent tools (Skill.agent_tools; docs/agent_main_path_plan.md 5d): read the saved calendars, compute
free slots from real data, and draft events on chosen slots.

Moved here from the engine (app/core/agent/tools.py), unchanged in what the model sees. ``find_free_slots`` keeps
the slots it computed in the run's scratch (ToolContext), and ``draft_calendar`` accepts only those: the model cannot
invent a time. ``strategy='spread'`` is the exam plan's search (skills/exam_planning/SKILL.md).
The draft re-reads the same calendars before it is shown, and goes through the TaskAgent's «Cho phép một lần» card like
a typed request; nothing here saves an event or sends a reminder.
"""
from __future__ import annotations

from datetime import date, datetime, time, timedelta
from typing import Literal
from uuid import uuid4

from pydantic import Field, model_validator

from app.core.clock import LOCAL_TZ
from app.core.skills.api import STUDENT_WORDS, AgentTool, Draft, ToolArguments, ToolContext, ToolRetry, ToolStop
from app.core.tasks.intent_schema import EventDraft, Intent
from app.skill_runtime.connections import google_calendar
from app.skill_runtime.personal_calendar import agent_data, calendar_store, student_words
from mcp_servers.services.study_profile import schedule_times

MAX_SLOTS = 24
MAX_SPREAD_SLOTS = 62  # strategy=spread: two a day over the longest range, four a day over two weeks
MAX_SESSIONS = 14      # of one draft: what one decision of the agent model can write (runtime.DECISION_TOKENS)
MAX_EVENTS = 100
GOOGLE_UNREADABLE = ('Không đọc được lịch Google (chưa kết nối hoặc hết hạn). Nếu người dùng không yêu cầu Google thì '
                     'đọc lại với scope=local và nói rõ chỉ đối chiếu lịch trên máy; nếu họ cần Google thì ask để họ '
                     'kết nối lại. Không coi Google là rảnh.')
SLOT_REFUSED = ('slot_id không có trong kết quả giờ trống hiện tại, đã qua, hoặc các khung chọn chồng nhau; chọn lại '
                'từ kết quả mới nhất.')
TOO_MANY_SESSIONS = ('Một bản nháp tối đa {limit} buổi, lời gọi này có {count} buổi; chưa lập bản nháp nào. Chia theo tuần '
                     'thành {drafts} bản: lập bản đầu ngay bây giờ với các buổi sớm nhất và nói rõ còn mấy bản.')
SLOT_CHANGED = 'Chưa xác minh lại được khoảng trống hoặc lịch vừa thay đổi. Chưa lưu lịch; hãy tìm lại giờ trống.'


RANGE_REFUSED = ('Khoảng tìm lịch phải từ 1 đến 31 ngày (to_day không trước from_day). Lịch lặp hằng tuần thì đọc một '
                 'khoảng ngắn là đủ thấy; cần xa hơn thì đọc từng khoảng')


class DateRange(ToolArguments):
    from_day: date
    to_day: date
    scope: Literal['local', 'all'] = 'local'

    @model_validator(mode='after')
    def bounded(self):
        if not 0 <= (self.to_day - self.from_day).days <= 30:
            raise ValueError(RANGE_REFUSED)
        return self


class FreeSlots(DateRange):
    duration_minutes: int = Field(ge=1, le=720)
    window_start: time = time(8)
    window_end: time = time(22)
    weekdays: list[int] = Field(default_factory=list, max_length=7)
    strategy: Literal['earliest', 'spread'] = Field(default='earliest', description=(
        'earliest: khung sớm trước, cho một hay vài buổi hẹn; spread: kế hoạch ôn thi, các khung không chồng nhau, rải đều '
        'trong ngày và trên cả khoảng, kèm usable_minutes'))
    max_minutes_per_day: int | None = Field(default=None, ge=1, le=1440, description='chỉ với spread: số phút tối đa mỗi ngày')

    @model_validator(mode='after')
    def validate_daily_limit(self):
        if self.max_minutes_per_day is not None:
            if self.strategy != 'spread':
                raise ValueError('max_minutes_per_day chỉ dùng với strategy=spread.')
            if self.max_minutes_per_day < self.duration_minutes:
                raise ValueError('max_minutes_per_day phải từ duration_minutes trở lên.')
        return self

    @model_validator(mode='after')
    def validate_window(self):
        if self.window_start >= self.window_end:
            raise ValueError('Khung tìm giờ trống phải kết thúc trong cùng ngày.')
        if any(t.tzinfo or t.second or t.microsecond for t in (self.window_start, self.window_end)):
            raise ValueError('Giờ phải là HH:MM theo giờ Việt Nam.')
        if any(day not in range(7) for day in self.weekdays):
            raise ValueError('Thứ phải từ 0 đến 6.')
        return self


class DraftSession(ToolArguments):
    slot_id: str = Field(min_length=1, max_length=60)
    title: str = Field(default='', max_length=200)  # '' takes the draft's common title
    description: str = Field(default='', max_length=2000)


class CalendarDraft(ToolArguments):
    # One slot, or several for "3 buổi ôn thi" (skill_specs 7.6 agent_run step 7): one draft for the whole set.
    # ``sessions``: each with its own title and description (an exam plan). More than MAX_SESSIONS is a ToolRetry
    # (``draft_calendar``), not a schema error: its message says how many drafts to make.
    slot_id: str | None = Field(default=None, min_length=1, max_length=60)
    slot_ids: list[str] = Field(default_factory=list, max_length=100)
    sessions: list[DraftSession] = Field(default_factory=list, max_length=100)
    title: str = Field(default='', max_length=200)
    reminder_minutes: int = Field(default=15, ge=0, le=1440)
    room: str = Field(default='', max_length=200)
    calendar_provider: Literal['local', 'google'] = 'local'

    @model_validator(mode='after')
    def one_or_more_slots(self):
        if not self.chosen():
            raise ValueError('Cần slot_id, slot_ids hoặc sessions.')
        if any(not self.words(slot_id)[0] for slot_id in self.chosen()):
            raise ValueError('Cần title chung, hoặc title riêng cho mọi buổi trong sessions.')
        return self

    def chosen(self):
        """The slot ids in order, each once."""
        return list(dict.fromkeys(([self.slot_id] if self.slot_id else []) + self.slot_ids
                                  + [session.slot_id for session in self.sessions]))

    def words(self, slot_id: str) -> tuple[str, str]:
        """(title, description) of a chosen slot: its session's own, else the draft's common title and no description."""
        own = next((session for session in self.sessions if session.slot_id == slot_id), None)
        return (own.title.strip() if own else '') or self.title.strip(), own.description.strip() if own else ''


def coverage(scope: str) -> str:
    # Worded so the model cannot read the Google case as "this computer only" (2026-12-15).
    if scope == 'all':
        return 'Đã đọc cả lịch trường/cá nhân đã lưu trên máy và lịch Google Calendar đã kết nối (đọc trực tiếp từ Google).'
    return 'Chỉ đối chiếu lịch trường/cá nhân đã lưu trên máy; chưa bao gồm lịch chưa nhập hoặc chưa đồng bộ.'


def busy(args):
    """Busy intervals in the range; with scope=all a Google read that fails is a ToolRetry (T-WF-10, T-X-07): the
    model sees why and may read this computer only, or ask when the student wanted Google."""
    try:
        return agent_data.schedule_snapshot(args)
    except Exception as exc:
        if args.scope == 'all':
            raise ToolRetry(GOOGLE_UNREADABLE) from exc
        raise


def day_slots(args, busy_intervals, now) -> list[tuple[list[datetime], list[datetime]]]:
    """For each day of the range (of ``weekdays``): its back-to-back free starts, and the other free starts on the
    30-minute grid (those overlap a back-to-back one)."""
    duration = timedelta(minutes=args.duration_minutes)
    intervals = [(datetime.fromisoformat(item['start']), datetime.fromisoformat(item['end'])) for item in busy_intervals]
    days = [args.from_day + timedelta(days=offset) for offset in range((args.to_day - args.from_day).days + 1)]
    per_day = []
    for current in (day for day in days if not args.weekdays or day.weekday() in args.weekdays):
        candidates = []
        candidate = datetime.combine(current, args.window_start, LOCAL_TZ)
        limit = datetime.combine(current, args.window_end, LOCAL_TZ)
        while candidate + duration <= limit:
            if candidate > now and not any(candidate < right and candidate + duration > left for left, right in intervals):
                candidates.append(candidate)
            candidate += timedelta(minutes=30)
        separate, last_end = [], None
        for start in candidates:
            if last_end is None or start >= last_end:
                separate.append(start)
                last_end = start + duration
        per_day.append((separate, [start for start in candidates if start not in separate]))
    return per_day


def evenly(items: list, count: int) -> list:
    """``count`` of the items, evenly spaced, the first and the last among them."""
    if count >= len(items):
        return list(items)
    if count <= 1:
        return items[:count]
    return [items[round(index * (len(items) - 1) / (count - 1))] for index in range(count)]


def spread_slots(args, busy_intervals, now) -> tuple[list[dict], int]:
    """(slots, usable minutes) for a plan over the whole range (strategy=spread). No two slots overlap; a day offers at
    most ``max_minutes_per_day`` of them, spaced over its free time, and every day has the same share of the places.
    The minutes count every session that fits, also those beyond the places shown, so the plan's feasibility check
    does not depend on MAX_SPREAD_SLOTS. A slot's id is its own time: the same search in a later turn gives the same
    ids, which an agreed plan still names."""
    duration = timedelta(minutes=args.duration_minutes)
    per_day = [separate for separate, _ in day_slots(args, busy_intervals, now)]
    share = max(1, MAX_SPREAD_SLOTS // max(1, len(per_day)))
    chosen, sessions = [], 0
    for starts in per_day:
        allowed = len(starts)
        if args.max_minutes_per_day is not None:
            allowed = min(allowed, args.max_minutes_per_day // args.duration_minutes)
        sessions += allowed
        chosen += evenly(starts, min(allowed, share))
    return ([{'slot_id': start.strftime('%Y-%m-%dT%H:%M'), 'day': start.date().isoformat(), 'start': start.strftime('%H:%M'),
              'end': (start + duration).strftime('%H:%M')} for start in chosen], sessions * args.duration_minutes)


def free_slots(args, busy_intervals, now):
    """Free slots spread over every day of the range: back-to-back slots first, then the 30-minute offsets, taken
    in rounds (each day's first, then each day's second…, at most MAX_SLOTS // days rounds, and at least 2). A round
    that does not fit takes evenly spaced days, so a month's search reaches its last week too. Before, the first
    day filled all 12 places (T-WF-08), and later a 31-day range stopped after 12 days (skills review 2026-12-08)."""
    duration = timedelta(minutes=args.duration_minutes)
    per_day = [separate + others for separate, others in day_slots(args, busy_intervals, now)]
    share = max(2, MAX_SLOTS // max(1, len(per_day)))
    chosen = []
    for round_index in range(share):
        offered = [starts[round_index] for starts in per_day if len(starts) > round_index]
        room = MAX_SLOTS - len(chosen)
        if len(offered) > room:
            offered = [offered[int(k * len(offered) / room)] for k in range(room)]
        chosen += offered
        if len(chosen) >= MAX_SLOTS:
            break
    return [{'slot_id': str(uuid4()), 'day': start.date().isoformat(), 'start': start.strftime('%H:%M'),
             'end': (start + duration).strftime('%H:%M')} for start in sorted(chosen)]


def read_schedule(args: DateRange, context: ToolContext) -> dict:
    """Reading is harmless, so Google is read whenever it is connected, even when the model left scope=local: a
    local-only answer made the agent tell the student their Google events did not exist (2026-12-15). A Google
    read that fails then falls back to this computer and says so; with scope=all it stays a ToolRetry."""
    note = ''
    if args.scope == 'local' and google_calendar.TOKEN_FILE.is_file():
        try:
            args = args.model_copy(update={'scope': 'all'})
            events = agent_data.schedule_snapshot(args)
        except Exception:
            args = args.model_copy(update={'scope': 'local'})
            events = busy(args)
            note = ' Không đọc được lịch Google lúc này (mất mạng hoặc phiên hết hạn); chưa thể nói lịch Google trống.'
    else:
        events = busy(args)
    return {'events': events[:MAX_EVENTS], 'truncated': len(events) > MAX_EVENTS, 'coverage': coverage(args.scope) + note}


def find_free_slots(args: FreeSlots, context: ToolContext) -> dict:
    found = {}
    if args.strategy == 'spread':
        slots, found['usable_minutes'] = spread_slots(args, busy(args), context.now)
    else:
        slots = free_slots(args, busy(args), context.now)
    context.scratch['slots'] = {item['slot_id']: item for item in slots}
    context.scratch['slot_scope'] = args.scope
    context.scratch['slot_range'] = {'from_day': str(args.from_day), 'to_day': str(args.to_day)}
    return {'slots': slots, **found, 'coverage': coverage(args.scope)}


def draft_calendar(args: CalendarDraft, context: ToolContext) -> Draft:
    """The chosen slots as one calendar_add draft, after checking they came from the latest search, are still ahead,
    do not overlap each other, and are still free in the same calendars."""
    count = len(args.chosen())
    if count > MAX_SESSIONS:
        raise ToolRetry(TOO_MANY_SESSIONS.format(limit=MAX_SESSIONS, count=count, drafts=-(-count // MAX_SESSIONS)))
    zone = context.now.tzinfo
    span = lambda item: (datetime.fromisoformat(item['day'] + 'T' + item['start']).replace(tzinfo=zone),
                         datetime.fromisoformat(item['day'] + 'T' + item['end']).replace(tzinfo=zone))
    slots = [context.scratch.get('slots', {}).get(slot_id) for slot_id in args.chosen()]
    found_slots = [slot for slot in slots if slot]
    # Candidate slots step every 30 minutes, so two chosen ones may overlap ("08:00–10:00", "08:30–10:30").
    overlapping = any(span(a)[0] < span(b)[1] and span(b)[0] < span(a)[1]
                      for index, a in enumerate(found_slots) for b in found_slots[index + 1:])
    if any(not slot or span(slot)[0] <= context.now for slot in slots) or overlapping:
        raise ToolRetry(SLOT_REFUSED)
    try:  # re-read the same coverage before presenting the draft, including Google
        # One read from the first to the last day: the slots are of one search, so at most 31 days apart.
        days = sorted(slot['day'] for slot in slots)
        taken = agent_data.schedule_snapshot(DateRange(from_day=days[0], to_day=days[-1], scope=context.scratch['slot_scope']))
        for slot in slots:
            left, right = span(slot)
            if any(left < datetime.fromisoformat(item['end']) and right > datetime.fromisoformat(item['start'])
                   for item in taken):
                raise ValueError('Khoảng trống vừa thay đổi; cần tìm lại trước khi lập bảng.')
    except Exception as exc:
        raise ToolStop(SLOT_CHANGED) from exc
    intent = Intent(action='calendar_add', continuation=False, calendar_provider=args.calendar_provider,
                    events=[{'title': title, 'notes': description, 'day': slot['day'], 'start': slot['start'],
                             'end': slot['end'], 'room': args.room, 'reminder_minutes': args.reminder_minutes}
                            for slot, (title, description) in zip(slots, map(args.words, args.chosen()))])
    return Draft(intent, {'slots': slots})


class CalendarChange(ToolArguments):
    """A calendar request with the times the student gave: the fields the intent model fills for the same request."""
    operation: Literal['add', 'update', 'delete']
    events: list[EventDraft] = Field(default_factory=list, max_length=MAX_EVENTS)
    query: str = Field(default='', max_length=200)
    from_day: date | None = None
    to_day: date | None = None
    target_index: int | None = Field(default=None, ge=1, le=2000)
    all_matches: bool = False
    delete_series: bool = False
    calendar_provider: Literal['local', 'google'] | None = None

    @model_validator(mode='after')
    def enough(self):
        if self.operation == 'add' and not self.events:
            raise ValueError('operation=add cần ít nhất một mục trong events.')
        if self.operation != 'add' and not (self.query or self.target_index or self.from_day or self.events):
            raise ValueError('Sửa/xóa cần query (tên lịch), target_index hoặc khoảng ngày để tìm đúng lịch.')
        return self


def draft_calendar_change(args: CalendarChange) -> Draft:
    """The request as an intent for the TaskAgent: it finds the events, checks them and shows «Cho phép một lần».
    In the chat the draft is first checked against the student's words (student_words.py); an MCP draft has none."""
    if args.operation != 'delete':
        words = STUDENT_WORDS.get()
        student_words.follow_weekdays(args.events, words)
        hour = student_words.unclear_hour(args.events, words)
        if hour is not None:
            raise ToolStop(student_words.ASK_PERIOD.format(hour=hour))
    intent = Intent(action=f'calendar_{args.operation}', continuation=False, **args.model_dump(exclude={'operation'}))
    return Draft(intent, {'operation': args.operation, 'events': len(args.events)})


class NoArguments(ToolArguments):
    pass


def reminder_channels(args: NoArguments, context: ToolContext) -> dict:
    """Whether Google Calendar, the only reminder channel, is connected now, and which upcoming events saved on this
    computer are on it: an event saved while Google was not signed in has no reminder."""
    now, upcoming = context.now, []
    for event in calendar_store.all_events():
        found = next(iter(schedule_times.readable_occurrences(event, now, now + timedelta(days=30))), None)
        if found:
            upcoming.append({'title': event['title'], 'next_start': found[0].isoformat(timespec='minutes'),
                             'on_google': bool(event.get('google_copy'))})
    upcoming.sort(key=lambda item: item['next_start'])
    return {'google_calendar_connected': google_calendar.has_session(),
            'upcoming_reminders': upcoming[:20], 'truncated': len(upcoming) > 20}


def render_channels(result: dict) -> str:
    lines = [f"Google Calendar: {'đã kết nối' if result['google_calendar_connected'] else 'chưa kết nối'}."]
    lines += [f"- {_clean(item['title'])} ({item['next_start']}): "
              + ('Google Calendar nhắc' if item['on_google'] else 'chưa có trên Google, không có thông báo nhắc') for item in result['upcoming_reminders']]
    return '\n'.join(lines)


class GoogleCopy(ToolArguments):
    query: str = Field(default='', max_length=200)


def draft_google_copy(args: GoogleCopy) -> Draft:
    """Saved events that are not on Google yet, as a draft to put them on Google (TaskAgent.calendar_mirror)."""
    return Draft(Intent(action='calendar_mirror', continuation=False, query=args.query.strip()), {'query': bool(args.query)})


def _change_title(arguments: dict) -> str:
    words = {'add': 'Lập bản nháp lịch', 'update': 'Lập bản nháp sửa lịch', 'delete': 'Lập bản nháp xóa lịch'}
    title = words.get(arguments.get('operation'), 'Lập bản nháp lịch')
    name = arguments.get('query') or next((event.get('title') for event in arguments.get('events') or []
                                           if isinstance(event, dict) and event.get('title')), '')
    return title + (f': {name}' if name else '')


def _day(value) -> str:
    try:
        return datetime.fromisoformat(str(value)[:10]).strftime('%d/%m')
    except ValueError:
        return ''


def _range_title(title: str, arguments: dict, *, google_if_connected: bool = False) -> str:
    """"Đọc lịch 01/12–07/12 (máy và Google)", "Tìm giờ trống 01/12–07/12, buổi 90 phút (trên máy)"."""
    days = '–'.join(filter(None, (_day(arguments.get('from_day')), _day(arguments.get('to_day')))))
    if days:
        title += f' {days}'
    if arguments.get('duration_minutes'):
        title += f", buổi {arguments['duration_minutes']} phút"
    if google_if_connected and arguments.get('scope') != 'all':
        return title + (' (máy và Google)' if google_calendar.TOKEN_FILE.is_file() else ' (trên máy)')
    return title + (' (máy và Google)' if arguments.get('scope') == 'all' else ' (trên máy)')


def _draft_title(arguments: dict) -> str:
    count = len(arguments.get('sessions') or arguments.get('slot_ids') or []) or (1 if arguments.get('slot_id') else 0)
    return 'Lập bản nháp lịch' + (f': {count} buổi' if count else '')


def _clean(value) -> str:
    return str(value).replace('|', '\\|').replace('\n', ' ')


def render_schedule(result: dict) -> str:
    lines = ['| Nội dung | Bắt đầu | Kết thúc |', '|---|---|---|']
    lines += ['| ' + ' | '.join(_clean(item[key]) for key in ('title', 'start', 'end')) + ' |'
              for item in result.get('events', [])]
    return (('Lịch đã đọc:\n' + '\n'.join(lines) if result.get('events') else 'Không có lịch đã lưu trong khoảng này.')
            + '\n' + result['coverage'] + ('\nChỉ hiển thị 100 mục đầu.' if result.get('truncated') else ''))


def render_slots(result: dict) -> str:
    lines = ['| Ngày | Bắt đầu | Kết thúc |', '|---|---|---|']
    lines += [f"| {slot['day']} | {slot['start']} | {slot['end']} |" for slot in result.get('slots', [])]
    return (('Các khoảng trống dự kiến:\n' + '\n'.join(lines) if result.get('slots')
             else 'Không tìm thấy khoảng trống phù hợp.')
            + (f"\nTổng giờ trống dùng được: {result['usable_minutes'] / 60:g} giờ ({result['usable_minutes']} phút)."
               if 'usable_minutes' in result else '') + '\n' + result['coverage'])


READ_SCHEDULE = AgentTool(
    name='read_schedule',
    description='Đọc lịch trường/cá nhân đã lưu; scope=all đọc thêm Google nếu đã kết nối.',
    arguments=DateRange, run=read_schedule, uses_context=True,
    title=lambda arguments: _range_title('Đọc lịch', arguments, google_if_connected=True),
    found=lambda result: f"{len(result.get('events', []))} lịch" + (' (chỉ xem 100 mục đầu)' if result.get('truncated') else ''),
    render=render_schedule,
)
FIND_FREE_SLOTS = AgentTool(
    name='find_free_slots',
    description=('Tính giờ trống từ dữ liệu thật, trả slot_id. Không tự đoán giờ trống. Kế hoạch ôn thi: strategy=spread '
                 'kèm max_minutes_per_day.'),
    arguments=FreeSlots, run=find_free_slots, uses_context=True,
    title=lambda arguments: _range_title('Tìm giờ trống', arguments),
    found=lambda result: f"{len(result.get('slots', []))} khoảng trống",
    render=render_slots,
)
DRAFT_CALENDAR = AgentTool(
    name='draft_calendar',
    description=('Lập bảng chờ người dùng chốt từ slot_id vừa tính; KHÔNG lưu lịch hay gửi thông báo. Các buổi cùng tên: '
                 f'slot_ids + title; mỗi buổi một tên: sessions (slot_id, title, description). Tối đa {MAX_SESSIONS} buổi.'),
    arguments=CalendarDraft, run=draft_calendar, uses_context=True, drafts=True,
    title=_draft_title,
)
REMINDER_CHANNELS = AgentTool(
    name='reminder_channels',
    description=('Đọc Google Calendar (kênh nhắc duy nhất) đã kết nối chưa, và lịch sắp tới nào đã có trên Google, nào '
                 'chưa nên không có thông báo nhắc (lịch lưu lúc Google chưa kết nối). Dùng khi sinh viên hỏi lịch nhắc '
                 'qua đâu, đã kết nối chưa, vì sao lịch không lên Google; trả lời từ kết quả, không mở thẻ Kết nối.'),
    arguments=NoArguments, run=reminder_channels, uses_context=True,
    title=lambda arguments: 'Xem kết nối và kênh nhắc lịch',
    found=lambda result: f"{len(result.get('upcoming_reminders', []))} lịch nhắc sắp tới",
    render=render_channels,
)
DRAFT_GOOGLE_COPY = AgentTool(
    name='draft_google_copy',
    description=('Lập bản nháp đưa lịch nhắc đã lưu trên máy mà chưa có trên Google lên Google Calendar; query = tên '
                 'lịch, rỗng = mọi lịch nhắc sắp tới chưa có trên Google. App hiện bảng và thẻ «Cho phép một lần», '
                 'KHÔNG tự gửi; Google chưa kết nối thì thẻ mời đăng nhập.'),
    arguments=GoogleCopy, run=draft_google_copy, drafts=True,
    title=lambda arguments: 'Lập bản nháp đưa lịch lên Google' + (f": {arguments['query']}" if arguments.get('query') else ''),
)
DRAFT_CALENDAR_CHANGE = AgentTool(
    name='draft_calendar_change',
    description=('Lập bản nháp thêm (add), sửa (update) hoặc xóa (delete) lịch theo đúng ngày giờ sinh viên đã nói; '
                 'app tìm lịch, kiểm tra trùng và hiện thẻ «Cho phép một lần», KHÔNG tự lưu. add: events (title, day, '
                 'start, end hoặc duration_minutes, room, reminder_minutes, weekdays + repeat_until khi lặp). '
                 'update/delete: query = tên lịch, hoặc target_index trong danh sách vừa đọc, from_day/to_day nếu '
                 'có; update kèm events chỉ gồm trường cần đổi. all_matches/delete_series chỉ khi sinh viên nói rõ. '
                 'Không tự chọn giờ: cần tìm giờ trống thì find_free_slots rồi draft_calendar. Thiếu ngày/giờ thì ask.'),
    arguments=CalendarChange, run=draft_calendar_change, drafts=True, title=_change_title,
)

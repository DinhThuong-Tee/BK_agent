"""The agent loop's tools of timetable-lookup:
- ``read_timetable``: a class or course looked up in the timetable file in data/tkb (lookup.py);
- ``read_portal_timetable``: the student's own timetable read from QLĐT (portal_timetable.py);
- ``draft_portal_timetable_calendar``: a calendar_add draft of the classes just read, only when the student asks to put
  them in the calendar; the run ends on the TaskAgent's card «Cho phép một lần»;
- ``draft_portal_timetable_refresh``: the saved classes fixed from QLĐT (task_refresh.py), only on request;
- ``draft_timetable_file_refresh``: the saved classes fixed from the term's timetable file (task_refresh.py), only on
  request;
- ``export_class_calendar``: the button that downloads the saved classes as an .ics file (saved_days.export_answer):
  the file is built on this computer and goes nowhere, so the run ends on that answer with no draft.

Main path only (AGENT_MAIN_PATH): the intent model does not pick the skill until a paid eval (skill.py)."""
from __future__ import annotations

from pydantic import Field

from app.core.progress import quoted
from app.core.skills.api import AgentTool, Draft, ToolArguments, ToolRetry, ToolStop
from app.core.tasks.helpers import reply
from app.core.tasks.intent_schema import Intent
from app.skill_runtime.timetable_lookup import portal_timetable
from mcp_servers.services.timetable_lookup import lookup, saved_days


class TimetableQuery(ToolArguments):
    query: str = Field(min_length=1, max_length=200)


class NoArguments(ToolArguments):
    pass


class PortalClasses(ToolArguments):
    codes: list[str] = Field(default_factory=list, max_length=30,
                             description='Mã lớp 6 số hoặc mã học phần sinh viên nêu; rỗng = mọi lớp vừa đọc.')


def run(args: TimetableQuery) -> dict:
    text, status = lookup.answer(args.query)
    return {'found': status == 'done', 'text': text}


def read_portal(args: NoArguments) -> dict:
    classes, status = portal_timetable.read(portal_timetable.AGENT_SIGN_IN_WAIT, own_steps=False)
    if classes is None:
        return {'found': False, 'classes': 0, 'text': portal_timetable.note(status)}
    return {'found': True, 'classes': len(classes), 'text': portal_timetable.render(classes)}


def draft_portal_calendar(args: PortalClasses) -> Draft:
    classes = portal_timetable.last()
    if classes is None:
        raise ToolRetry('Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua: gọi read_portal_timetable trước.')
    intent, note = portal_timetable.calendar_intent(classes, args.codes)
    if intent is None:
        raise ToolStop(note + ' Chưa lưu lịch nào.')
    return Draft(intent, {'events': len(intent.events)})


def draft_portal_refresh(args: NoArguments) -> Draft:
    if portal_timetable.last() is None:
        raise ToolRetry('Chưa có thời khóa biểu QLĐT đọc trong 30 phút qua: gọi read_portal_timetable trước.')
    from app.skill_runtime.personal_calendar.task_calendar import CLASS_REFRESH_QLDT
    return Draft(Intent(action='calendar_update', continuation=False, query=CLASS_REFRESH_QLDT), {'source': 'qldt'})


def draft_file_refresh(args: NoArguments) -> Draft:
    from app.skill_runtime.personal_calendar.task_calendar import CLASS_REFRESH
    return Draft(Intent(action='calendar_update', continuation=False, query=CLASS_REFRESH), {'source': 'file'})


def export_calendar(args: NoArguments) -> Draft:
    return Draft(None, {'export': 'ics'}, response=reply(*saved_days.export_answer()))


READ_TIMETABLE = AgentTool(
    name='read_timetable',
    description=('Tra thời khóa biểu của Trường từ file TKB đã tải: giờ, phòng, tuần học của lớp. '
                 'query: mã lớp 6 số, mã học phần (ví dụ "IT3080") hoặc tên học phần (ví dụ "bóng đá 1 2"), có thể thêm thứ, buổi '
                 '(sáng/chiều/tối) và kỳ (ví dụ "20261"). found=false thì text nói thiếu gì; không tự đoán lịch học. '
                 'Không đăng ký lớp.'),
    arguments=TimetableQuery,
    run=run,
    title=lambda arguments: 'Tra thời khóa biểu' + (': ' + quoted(str(arguments['query']), 40)
                                                    if arguments.get('query') else ''),
    found=lambda result: 'Có lớp phù hợp' if result.get('found') else 'Chưa có kết quả',
    render=lambda result: result.get('text', ''),
    main_path_only=True,
)
READ_PORTAL_TIMETABLE = AgentTool(
    name='read_portal_timetable',
    description=('Đọc thời khóa biểu của chính sinh viên trên cổng QLĐT trong cửa sổ Chrome của app; '
                 'chưa đăng nhập thì app chờ sinh viên đăng nhập trong cửa sổ đó. Dùng khi sinh viên hỏi thời khóa biểu '
                 '/ lịch học của mình kỳ này. Chỉ đọc, không đưa gì vào lịch. found=false thì text nói lý do. Trả lời '
                 'bằng bảng trong text, giữ nguyên lời mời ở cuối; không tự đưa lớp vào lịch.'),
    arguments=NoArguments,
    run=read_portal,
    title=lambda arguments: portal_timetable.READING,
    found=lambda result: f"{result.get('classes', 0)} lớp" if result.get('found') else 'Chưa đọc được',
    render=lambda result: result.get('text', ''),
    main_path_only=True,
)
DRAFT_PORTAL_TIMETABLE_CALENDAR = AgentTool(
    name='draft_portal_timetable_calendar',
    description=('CHỈ khi sinh viên yêu cầu rõ đưa thời khóa biểu / các lớp vừa đọc từ QLĐT vào lịch: lập bản nháp lịch '
                 'nhắc hằng tuần cho các lớp đó (codes rỗng = mọi lớp), dừng ở thẻ «Cho phép một lần»; KHÔNG lưu. Cần '
                 'read_portal_timetable trong 30 phút qua. Lớp đã có trong lịch được bỏ qua.'),
    arguments=PortalClasses,
    run=draft_portal_calendar,
    title=lambda arguments: 'Lập bản nháp đưa thời khóa biểu QLĐT vào lịch',
    drafts=True,
    main_path_only=True,
)
DRAFT_PORTAL_TIMETABLE_REFRESH = AgentTool(
    name='draft_portal_timetable_refresh',
    description=('CHỈ khi sinh viên yêu cầu cập nhật / sửa lịch học đã lưu theo QLĐT: lập bản nháp sửa phòng, giờ, tuần '
                 'học và bỏ nhắc các buổi QLĐT ghi nghỉ của các lớp đã có trong lịch, dừng ở '
                 'thẻ «Cho phép một lần»; KHÔNG lưu. Gọi read_portal_timetable ngay trước đó trong lượt này.'),
    arguments=NoArguments,
    run=draft_portal_refresh,
    title=lambda arguments: 'Lập bản nháp sửa lịch học đã lưu theo QLĐT',
    drafts=True,
    main_path_only=True,
)
DRAFT_TIMETABLE_FILE_REFRESH = AgentTool(
    name='draft_timetable_file_refresh',
    description=('CHỈ khi sinh viên yêu cầu sửa lịch học đã lưu cho khớp file TKB của kỳ (đổi phòng, giờ, tuần học sau '
                 'khi có file TKB mới, hay sau mcp__timetable__compare_timetable): lập bản nháp sửa các lịch nhắc của lớp đã lưu theo '
                 'file, dừng ở thẻ «Cho phép một lần»; KHÔNG lưu. Lớp hủy hay không còn trong file không vào nháp. '
                 'Sửa theo QLĐT thì dùng draft_portal_timetable_refresh.'),
    arguments=NoArguments,
    run=draft_file_refresh,
    title=lambda arguments: 'Lập bản nháp sửa lịch học theo file TKB',
    drafts=True,
    main_path_only=True,
)
EXPORT_CLASS_CALENDAR = AgentTool(
    name='export_class_calendar',
    description=('Khi sinh viên muốn tải / xuất lịch học thành tệp .ics (để nhập vào điện thoại, Google Calendar, '
                 'Outlook): trả nút «Tải tệp lịch học (.ics)» các lớp đã lưu trên máy. Tệp chỉ tạo trên máy, không gửi '
                 'đi đâu. Không có arguments.'),
    arguments=NoArguments,
    run=export_calendar,
    title=lambda arguments: 'Tạo tệp lịch học (.ics)',
    drafts=True,
    main_path_only=True,
)

"""The agent loop's ``estimate_progress`` tool: CPA and credits computed from the grades saved in the study profile.

Only the local estimate (progress.answer): it never opens the QLĐT window, which ``get_gpa`` does. Main path only
(AGENT_MAIN_PATH): the intent model does not pick the skill until a paid eval (skill.py).

``get_gpa``, ``get_marks`` and ``get_program`` read the per-term summary, the marks per course and the training
programme as API tools only (``Skill.api_tools``: POST /v1/tools/academic-progress/<name>, called by the tools
of the MCP server mcp_servers, mcp_servers/tools/<name>/): they read QLĐT / ctt-sis in the app's Chrome window, waiting for the sign-in there,
and save nothing. They are not offered to the agent loop, so its prompt is unchanged.

The MCP server ``mcp_servers`` serves the four as tools (docs/mcp_server_plan.md, bước 4c): ``estimate_progress`` in
its own process, ``get_gpa``/``get_marks``/``get_program`` forwarded to the routes above; those wrappers go once the
agent loop calls the server (4h).
"""
from __future__ import annotations

from app.core.skills.api import AgentTool, Draft, ToolArguments, ToolRetry, ToolStop
from app.skill_runtime.academic_progress import portal_marks, portal_program, portal_summary
from mcp_servers.services.academic_progress import progress


class NoArguments(ToolArguments):
    pass


def run(args: NoArguments) -> dict:
    text, status = progress.answer()
    return {'found': status == 'done', 'text': text}


ESTIMATE_PROGRESS = AgentTool(
    name='estimate_progress',
    description=('Tính CPA, tín chỉ đã tính và tín chỉ tích lũy từ điểm sinh viên đã lưu trong hồ sơ (không phải số '
                 'liệu chính thức của Trường; không mở cổng QLĐT). Không có arguments. Nêu lại các giả định trong text '
                 'khi trả lời; found=false thì text nói thiếu dữ kiện gì.'),
    arguments=NoArguments,
    run=run,
    title=lambda arguments: 'Tính tiến độ học tập từ hồ sơ',
    found=lambda result: 'Đã tính' if result.get('found') else 'Chưa đủ dữ kiện',
    render=lambda result: result.get('text', ''),
    main_path_only=True,
)


def draft_save_marks(args: NoArguments) -> Draft:
    """The marks read on ctt-sis in the last 30 minutes (``get_marks``) as an index_document draft of the study
    profile: one fact per course, its highest letter grade. The run ends on the TaskAgent's card; nothing is saved
    before the student confirms, and a mark other than the saved one needs «chốt thay thế»."""
    attempts = portal_marks.last()
    if attempts is None:
        raise ToolRetry('Chưa có điểm đọc trên ctt-sis trong 30 phút qua: gọi mcp__mcp_servers__get_marks trước.')
    intent, note = portal_marks.save_intent(attempts)
    if intent is None:
        raise ToolStop(note)
    return Draft(intent, {'courses': len(intent.facts)})


DRAFT_SAVE_MARKS = AgentTool(
    name='draft_save_marks',
    description=('CHỈ khi sinh viên yêu cầu lưu điểm vừa đọc trên ctt-sis vào hồ sơ học tập (để tính CPA khi không đọc '
                 'được cổng): lập bản nháp lưu mỗi môn một dòng với lần điểm chữ cao nhất, dừng ở thẻ xác nhận; KHÔNG '
                 'lưu. Cần mcp__mcp_servers__get_marks trong 30 phút qua. Không có arguments.'),
    arguments=NoArguments,
    run=draft_save_marks,
    title=lambda arguments: 'Lập bản nháp lưu điểm vào hồ sơ học tập',
    drafts=True,
    main_path_only=True,
)


def _answer(command) -> dict:
    text, status = command()
    return {'found': status == 'done', 'text': text}


def _api_tool(name: str, description: str, command, title: str) -> AgentTool:
    # verbatim: the portal's tables reach the student as read (every row and number), not copied by the agent model.
    return AgentTool(name=name, description=description, arguments=NoArguments,
                     run=lambda args: _answer(command), title=lambda arguments: title,
                     render=lambda result: result.get('text', ''), verbatim=True)


GET_GPA = _api_tool(
    'get_gpa',
    'Lấy bảng điểm tổng hợp từng học kỳ của chính sinh viên trên cổng QLĐT (GPA, CPA, tín chỉ, mức cảnh báo). Chỉ '
    'đọc; chưa đăng nhập thì app chờ sinh viên đăng nhập trong cửa sổ Chrome của app. Đọc cổng không '
    'được thì text nói lý do rồi đưa phần tính từ điểm đã lưu trong hồ sơ. Không có arguments.',
    portal_summary.command_answer, 'Đọc bảng điểm tổng hợp trên QLĐT')
GET_MARKS = _api_tool(
    'get_marks',
    'Lấy điểm từng môn của chính sinh viên trên ctt-sis (điểm quá trình, điểm thi, điểm chữ, cả các lần học lại). '
    'Chỉ đọc, không lưu vào hồ sơ; chưa đăng nhập thì app chờ trong cửa sổ Chrome. Không có arguments.',
    portal_marks.command_answer, 'Đọc điểm từng môn trên ctt-sis')
GET_PROGRAM = _api_tool(
    'get_program',
    'Lấy chương trình đào tạo của chính sinh viên trên ctt-sis: môn theo loại học phần, học kỳ khuyến nghị, tín chỉ, '
    'điểm chữ khi đã học, tín chỉ từng nhóm. Chỉ đọc; chưa đăng nhập thì app chờ trong '
    'cửa sổ Chrome. Không có arguments.',
    portal_program.command_answer, 'Đọc chương trình đào tạo trên ctt-sis')

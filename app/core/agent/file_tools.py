"""The work folder for the agent (docs/work_folder.md; docs/packaging_plan.md, bước 8g): the four tools of the MCP
sub-server ``files``, in the catalogue only while the student has chosen a folder. Without one the prompt is the measured
one and costs nothing more.

- ``list_files``, ``search_files``, ``read_file`` (reads) run on the MCP server, which looks the folder up at each call. A
  Word, PDF, PowerPoint or Excel file is read here instead: the code that takes the text out of it is a skill's
  (``Skill.document_text``), and the server does not import the app's skills.
- ``draft_file_changes`` (asks first) stops the run at the ``file_changes`` card, which shows every changed line and every new name. It is
  the ``mcp_call`` card's way (agent/calls.py): only «Cho phép một lần» on that card, within ten minutes, runs it, and a
  typed "ok" never does. Then the plan is made again from the disk and must be the one the card showed (``PLANNED``), so
  the student never allows one thing and gets another.

There is no tool that runs a command or a program, and none takes a folder: the model names files inside the chosen one."""
from __future__ import annotations

import os
from typing import Callable

from app.core import file_changes
from app.core.agent import mcp_tools
from app.core.mcp import remote_check, server_link
from app.core.skills import bridge as skill_bridge
from app.core.skills.api import AgentTool, ToolContext, ToolRetry
from mcp_servers.services.work_folder import folder as work_folder
from mcp_servers.services.work_folder import inside, reading

SERVER = 'files'
WRITE = mcp_tools.full_name(SERVER, 'draft_file_changes')
PLANNED = 'file_changes'  # scratch: the mark of the plan the card shows
ASKS = {'server': SERVER, 'server_title': 'Thư mục làm việc', 'tool': 'draft_file_changes', 'where': ''}
DOCUMENT_BYTES = 20_000_000
# One decision may carry NEW_CHARS of new text: more tokens, and longer to write them, than any other tool needs.
DECISION_TOKENS = 6000
DECISION_SECONDS = 90
CARD_TEXT = ('Mình đề xuất: {summary}. Chưa ghi gì vào thư mục «{folder}»: hãy xem từng thay đổi dưới đây, rồi bấm «Cho phép '
             'một lần» để ghi đúng các thay đổi này, hoặc «Từ chối».')
DONE_WORDS = {'edit': 'sửa', 'create': 'tạo', 'delete': 'xóa', 'move': 'chuyển'}

_document: dict = {'key': None, 'text': ''}  # the last document read, for its next pages


def _server_read(name: str) -> Callable:
    def run(arguments) -> dict:
        answer = server_link.call(name, arguments.model_dump(exclude_none=True))
        if answer['failed']:
            raise ToolRetry(answer['text'])
        return answer['data']
    return run


def _read_file(arguments) -> dict:
    values = arguments.model_dump(exclude_none=True)
    if not str(values.get('path') or '').lower().rstrip('. ').endswith(reading.DOCUMENTS):
        return _server_read('read_file')(arguments)
    _check('read_file', values)
    try:
        place = reading.existing(work_folder.current(), values['path'])
        info = os.stat(place.path)
        key = (place.path, info.st_mtime_ns, info.st_size)
        if _document['key'] != key:
            data = reading.read_bytes(place, DOCUMENT_BYTES)
            _document.update(key=key, text=skill_bridge.document_text(place.shown.rsplit('/', 1)[-1], data))
        return reading.page(place.shown, _document['text'], values.get('start_line', 1), 'Đây là chữ trích từ tệp; app không sửa được tệp này.')
    except (work_folder.Unavailable, inside.Refused) as failure:
        raise ToolRetry(str(failure)) from None
    except OSError:
        raise ToolRetry('Không mở được tệp này: tệp đang bị chương trình khác giữ hoặc không có quyền đọc.') from None


def _check(name: str, values: dict) -> None:
    refused = remote_check.arguments_refusal(server_link.manifests()[name]['inputSchema'], values)
    if refused:
        raise ToolRetry(refused)


def _planned(values: dict) -> file_changes.Plan:
    _check('draft_file_changes', values)
    try:
        return file_changes.plan(values['summary'], values['changes'])
    except file_changes.ChangeError as failure:
        raise ToolRetry(str(failure)) from None


def target(values: dict, scratch: dict) -> dict:
    """What the card shows of the changes (agent/calls.py ``ask``); ToolRetry when they cannot be made."""
    ready = _planned(values)
    scratch[PLANNED] = ready.mark
    folder = ready.root.rstrip('\\/').rsplit('\\', 1)[-1]
    return {**ASKS, 'card': ready.card(), 'text': CARD_TEXT.format(summary=ready.summary.rstrip('. '), folder=folder)}


def _write(arguments, context: ToolContext) -> dict:
    """Runs only from the card's button (runtime._answered_call)."""
    allowed = context.scratch.pop(PLANNED, None)
    ready = _planned(arguments.model_dump(exclude_none=True))
    if ready.mark != allowed:
        raise ToolRetry(file_changes.CHANGED)
    try:
        written = file_changes.apply(ready)
    except file_changes.ChangeError as failure:
        raise ToolRetry(str(failure)) from None
    files = ', '.join(f"{DONE_WORDS[file['action']]} {'thư mục ' if file.get('is_folder') else ''}{file['path']}" + (f" thành {file['to']}" if file.get('to') else '') for file in written['files'])
    return {'text': f'Sinh viên đã duyệt và app đã ghi xong: {files}. Sinh viên hoàn tác được bằng nút «Hoàn tác» trên thẻ.',
            'written': {'type': 'file_changes_done', 'change_id': written['id'], 'folder': written['folder'], 'files': written['files']}}


def _render_list(result: dict) -> str:
    where = '/'.join(filter(None, [result.get('work_folder'), result.get('folder')]))
    rows = [f"- {entry['path']}" + (f" ({entry['size']}, sửa {entry['changed']})" if entry.get('size') else '') for entry in result.get('entries') or []]
    return '\n'.join(filter(None, [f'Trong thư mục làm việc «{where}»:', *(rows or ['(trống)']), result.get('note')]))


def _render_search(result: dict) -> str:
    rows = [f'- {name}' for name in result.get('names') or []] + [f"- {row['path']}, dòng {row['line']}: {row['text']}" for row in result.get('lines') or []]
    return '\n'.join(filter(None, [f"Tìm «{result.get('text')}» trong thư mục làm việc:", *(rows or ['(không thấy)']), result.get('note')]))


def _render_read(result: dict) -> str:
    return '\n'.join(filter(None, [f"Tệp {result.get('path')}, dòng {result.get('lines')}:", result.get('text'), result.get('note')]))


def _name(arguments: dict, key: str) -> str:
    return str(arguments.get(key) or '')[:80]


# name: (run, title, found, render, uses_context)
_TOOLS = {
    'list_files': (_server_read('list_files'), lambda arguments: ' '.join(filter(None, ['Xem thư mục', _name(arguments, 'folder') or 'làm việc'])),
                   lambda result: f"{len(result.get('entries') or [])} mục", _render_list, False),
    'search_files': (_server_read('search_files'), lambda arguments: f"Tìm «{_name(arguments, 'text')}» trong thư mục",
                     lambda result: f"{len(result.get('names') or []) + len(result.get('lines') or [])} kết quả", _render_search, False),
    'read_file': (_read_file, lambda arguments: f"Đọc {_name(arguments, 'path')}", lambda result: f"dòng {result.get('lines')}", _render_read, False),
    'draft_file_changes': (_write, lambda arguments: f"Đề xuất thay đổi {len(arguments.get('changes') or [])} tệp",
                           lambda result: 'Đã ghi' if result.get('written') else '', lambda result: result.get('text') or '', True),
}
_built: dict = {'key': None, 'tools': {}}


def enabled() -> bool:
    return work_folder.chosen() is not None


def tools() -> dict[str, AgentTool]:
    """The tools by the catalogue's name, with the words and schema of their tool.yaml; {} without a folder."""
    if not enabled():
        return {}
    manifests = server_link.manifests()
    if _built['key'] != id(manifests):
        found = {}
        for name, (run, title, detail, render, uses_context) in _TOOLS.items():
            manifest = manifests[name]
            found[mcp_tools.full_name(SERVER, name)] = AgentTool(
                name=mcp_tools.full_name(SERVER, name), description=' '.join(manifest['description'].split()),
                arguments=mcp_tools.arguments_model(SERVER, {'name': name, 'input_schema': manifest['inputSchema']}),
                run=run, title=title, found=detail, render=render, uses_context=uses_context)
        _built.update(key=id(manifests), tools=found, manifests=manifests)
    return _built['tools']


def written(trace: list[dict]) -> list[dict]:
    """The steps of a run that wrote to files, each result with its ``written`` card."""
    return [item['result'] for item in trace if isinstance(item.get('result'), dict) and item['result'].get('written')]

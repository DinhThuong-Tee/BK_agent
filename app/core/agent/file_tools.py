"""The files of the student's computer for the agent (docs/computer_files.md): the tools of the MCP sub-server ``files``, in
the catalogue only while the student has the switch on (Cài đặt → Tệp trên máy). Without it the prompt is the measured one
and costs nothing more; what a request for a file then gets is ``asks_for_files`` and the card that turns it on.

- ``list_files``, ``search_files``, ``read_file`` run at once, here in the app: only the app takes the text out of a Word,
  PDF, PowerPoint or Excel file, and only it knows which name a masked one stands for.
- ``edit_file_copy`` runs at once too, because it writes nothing the student has: it makes an edited copy, or a new file, in
  the app's own data (file_copies.py). The student looks at it in the app, then saves it or drops it.
- ``draft_file_changes`` (rename, move, delete) asks first. The run stops at the ``file_changes`` card, the ``mcp_call`` card's
  way (agent/calls.py): only «Cho phép một lần» on that card, within ten minutes, runs it, and a typed "ok" never does.
  Then the plan is made again from the disk and must be the one the card showed (``PLANNED``).

There is no tool that runs a command or a program."""
from __future__ import annotations

import os
import re
from collections import OrderedDict
from typing import Callable

from app.core import file_changes, file_copies, masked_names
from app.core.agent import mcp_tools
from app.core.documents import formats, office, pdf
from app.core.documents.ooxml import Unreadable
from app.core.mcp import remote_check, server_link
from app.core.routing_text import fold
from app.core.skills import bridge as skill_bridge
from app.core.skills.api import AgentTool, ToolContext, ToolRetry
from mcp_servers.services.computer_files import inside, places, reading

SERVER = 'files'
WRITE = mcp_tools.full_name(SERVER, 'draft_file_changes')
PLANNED = 'file_changes'  # scratch: the mark of the plan the card shows
ASKS = {'server': SERVER, 'server_title': 'Tệp trên máy', 'tool': 'draft_file_changes', 'where': ''}
# One decision may carry the whole new text of a file: more tokens, and longer to write them, than any other tool needs.
DECISION_TOKENS = 8000
DECISION_SECONDS = 100
CARD_TEXT = ('Mình đề xuất: {summary}. Chưa đổi gì trên máy: hãy xem từng mục dưới đây, rồi bấm «Cho phép một lần» để làm đúng '
             'như vậy, hoặc «Từ chối».')
DONE_WORDS = {'delete': 'xóa', 'move': 'chuyển'}
SEARCH_PDF_SECONDS = 1.5  # of one PDF, in a search
KEPT_CHARS = 20_000_000   # text of documents kept in memory, so that a second search does not read them again

OFF_TEXT = ('Mình chưa được phép xem tệp trên máy này. Bấm «Cho phép xem tệp» dưới đây, mình sẽ làm tiếp yêu cầu này ngay. Khi đó mình tìm '
            'và đọc được tài liệu trên các ổ đĩa của máy; tệp gốc không bao giờ bị sửa, vì mình chỉ làm bản sửa riêng cho bạn xem và tải về.')
_WHERE = r'(?:(?:trong|tren|o|cua|tu) (?:may(?: tinh)?|laptop|lap|pc|desktop|o (?:dia|cung|[a-z]))|(?:may tinh|laptop|may) (?:cua )?(?:toi|minh|em|tao))\b'
_WHAT = r'\b(?:tep|file|files|tai lieu|thu muc|folder|word|excel|pdf|powerpoint|slide|van ban)\b'
_PATH = re.compile(r'(?<![\w/])[A-Za-z]:[\\/]')

_texts: OrderedDict[tuple, str] = OrderedDict()


def asks_for_files(question: str) -> bool:
    """A request for a file of the computer («trong máy tôi có tài liệu về xác suất không?»), for when the switch is off."""
    plain = ' '.join(fold(question).split())
    return bool(_PATH.search(question) or re.search(r'\b' + _WHERE, plain) and re.search(_WHAT, plain))


def _said(read: Callable) -> Callable:
    """``read`` with every refusal as a ToolRetry, which the model reads."""
    def run(*arguments) -> dict:
        try:
            places.check()
            return read(*arguments)
        except (places.Unavailable, inside.Refused, Unreadable, file_copies.CopyError) as failure:
            raise ToolRetry(str(failure)) from None
        except OSError:
            raise ToolRetry('Không mở được tệp này: tệp đang bị chương trình khác giữ hoặc không có quyền đọc.') from None
    return run


def _values(name: str, arguments) -> dict:
    values = arguments.model_dump(exclude_none=True)
    refused = remote_check.arguments_refusal(server_link.manifests()[name]['inputSchema'], values)
    if refused:
        raise ToolRetry(refused)
    return values


# --- Reading ----------------------------------------------------------------------------------------------------------

def _kept(key: tuple, read: Callable[[], str]) -> str:
    if key in _texts:
        _texts.move_to_end(key)
        return _texts[key]
    _texts[key] = read()
    while sum(map(len, _texts.values())) > KEPT_CHARS and len(_texts) > 1:
        _texts.popitem(last=False)
    return _texts[key]


def _document(name: str, data: bytes) -> str:
    """The text of a document as ``edit_file_copy`` finds it again. An old format becomes the new one first when Office is
    here; without it, and for a file in a font of before Unicode, the reader of attachments, whose text cannot be edited."""
    ending = formats.suffix(name)
    if ending in formats.OLD:
        if not office.available(ending):
            return skill_bridge.document_text(name, data)
        name, data = name[:-len(ending)] + office.MODERN[ending], office.modern(data, ending)
    text = formats.text(name, data)
    return skill_bridge.document_text(name, data) if len(re.findall('[µ¸¶·¹]', text)) > 20 else text  # TCVN3, as .VnTime


def _searched_text(path: str, info: os.stat_result) -> str:
    """The text of a document for a search: '' when it cannot be read, never Office, and of a long PDF its first pages."""
    name = os.path.basename(path)

    def read() -> str:
        try:
            with open(path, 'rb') as file:
                data = file.read(reading.DOCUMENT_BYTES)
            if name.lower().endswith('.pdf'):
                return pdf.text(data, seconds=SEARCH_PDF_SECONDS)
            return skill_bridge.document_text(name, data) if formats.suffix(name) in formats.OLD else formats.text(name, data)
        except Exception:  # noqa: BLE001 - a stranger's broken file must not end the search
            return ''
    return _kept(('search', path, info.st_mtime_ns, info.st_size), read)


def _list(arguments) -> dict:
    values = _values('list_files', arguments)
    folder = values.get('folder', '')
    if folder.strip().rstrip('/') == file_copies.PREFIX:
        return {'folder': file_copies.PREFIX, 'entries': [{'path': file_copies.path_of(found), 'size': reading.size(found['size'])}
                                                          for found in file_copies.recent()]}
    return reading.list_files(masked_names.real_path(folder) if folder.strip() else '', values.get('deep', False))


def _search(arguments) -> dict:
    values = _values('search_files', arguments)
    folder = values.get('folder', '')
    return reading.search_files(values['text'], masked_names.real_path(folder) if folder.strip() else '', _searched_text)


def _read(arguments) -> dict:
    values = _values('read_file', arguments)
    path, start = values['path'], values.get('start_line', 1)
    if file_copies.is_copy(path):
        name, data = file_copies.read(path)
        return reading.page(path, formats.text(name, data), start, 'Đây là bản sửa app đang giữ; sửa tiếp bằng edit_file_copy với chính path này.')
    place = reading.existing(masked_names.real_path(path))
    if not place.path.lower().endswith(reading.DOCUMENTS):
        return reading.read_file(place.shown, start)
    info = os.stat(place.path)
    text = _kept(('read', place.path, info.st_mtime_ns, info.st_size), lambda: _document(place.name, reading.read_bytes(place, reading.DOCUMENT_BYTES)))
    return reading.page(place.shown, text, start, 'Muốn sửa thì dùng edit_file_copy'
                        + (' với cells.' if formats.suffix(place.name) in ('.xlsx', '.xls') else ', old chép nguyên văn từ đây.'))


# --- An edited copy ---------------------------------------------------------------------------------------------------

def _edit_copy(arguments) -> dict:
    values = _values('edit_file_copy', arguments)
    found = file_copies.make(values['summary'], values['path'], values.get('edits'), values.get('cells'), values.get('content'))
    of = f"bản sửa của {found['source']}; tệp gốc giữ nguyên" if found['source'] else 'tệp mới'
    return {'text': f"App đã làm xong {of}. Bản này ở path {file_copies.path_of(found)} (dùng path đó để đọc hay sửa tiếp), thêm {found['added']} dòng, "
                    f"bớt {found['removed']} dòng. Sinh viên bấm «Xem bản sửa» để kiểm tra trong app, rồi «Tải về» nếu ưng, hoặc nói cần sửa gì thêm.",
            'written': {'type': 'file_copy', 'copy_id': found['id'], **{key: found[key] for key in ('name', 'source', 'summary', 'kind', 'added', 'removed')}}}


# --- Rename, move, delete ---------------------------------------------------------------------------------------------

def _planned(arguments) -> file_changes.Plan:
    values = _values('draft_file_changes', arguments)
    try:
        return file_changes.plan(values['summary'], values['changes'])
    except file_changes.ChangeError as failure:
        raise ToolRetry(str(failure)) from None


class _Plain:
    """The card's arguments, kept as a dict, where ``_values`` takes a tool's."""
    def __init__(self, values: dict) -> None:
        self.values = values

    def model_dump(self, **_) -> dict:
        return self.values


def target(values: dict, scratch: dict) -> dict:
    """What the card shows of the changes (agent/calls.py ``ask``); ToolRetry when they cannot be made."""
    ready = _planned(_Plain(values))
    scratch[PLANNED] = ready.mark
    return {**ASKS, 'card': ready.card(), 'text': CARD_TEXT.format(summary=ready.summary.rstrip('. '))}


def _write(arguments, context: ToolContext) -> dict:
    """Runs only from the card's button (runtime._answered_call)."""
    allowed = context.scratch.pop(PLANNED, None)
    ready = _planned(arguments)
    if ready.mark != allowed:
        raise ToolRetry(file_changes.CHANGED)
    try:
        written = file_changes.apply(ready)
    except file_changes.ChangeError as failure:
        raise ToolRetry(str(failure)) from None
    files = ', '.join(f"{DONE_WORDS[file['action']]} {'thư mục ' if file.get('is_folder') else ''}{file['path']}" + (f" thành {file['to']}" if file.get('to') else '') for file in written['files'])
    return {'text': f'Sinh viên đã duyệt và app đã làm xong: {files}. Sinh viên hoàn tác được bằng nút «Hoàn tác» trên thẻ.',
            'written': {'type': 'file_changes_done', 'change_id': written['id'], 'files': written['files']}}


# --- The catalogue ----------------------------------------------------------------------------------------------------

def _render_list(result: dict) -> str:
    rows = [f"- {entry['path']}" + (f" ({', '.join(filter(None, [entry['size'], entry.get('changed') and 'sửa ' + entry['changed']]))})" if entry.get('size') else '')
            for entry in result.get('entries') or []]
    return '\n'.join(filter(None, [f"Trong «{result.get('folder')}»:" if result.get('folder') else 'Trên máy này:', *(rows or ['(trống)']), result.get('note')]))


def _render_search(result: dict) -> str:
    rows = [f'- thư mục {path}' for path in result.get('folders') or []]
    for file in result.get('files') or []:
        rows.append(f"- {file['path']} ({file['size']}, sửa {file['changed']})")
        rows += [f"  dòng {line['line']}: {line['text']}" for line in file.get('lines') or []]
    return '\n'.join(filter(None, [f"Tìm «{result.get('text')}» trên máy:", *(rows or ['(không thấy)']), result.get('note')]))


def _render_read(result: dict) -> str:
    return '\n'.join(filter(None, [f"Tệp {result.get('path')}, dòng {result.get('lines')}:", result.get('text'), result.get('note')]))


def _name(arguments: dict, key: str) -> str:
    return str(arguments.get(key) or '').replace('\\', '/').rstrip('/').rsplit('/', 1)[-1][:80]


def _files(result: dict) -> str:
    return f"{len(result.get('files') or []) + len(result.get('folders') or [])} kết quả"


# name: (run, title, found, render, uses_context)
_TOOLS = {
    'list_files': (_said(_list), lambda arguments: f"Xem thư mục {_name(arguments, 'folder')}" if arguments.get('folder') else 'Xem các ổ đĩa trên máy',
                   lambda result: f"{len(result.get('entries') or [])} mục", _render_list, False),
    'search_files': (_said(_search), lambda arguments: f"Tìm «{str(arguments.get('text') or '')[:80]}» trên máy", _files, _render_search, False),
    'read_file': (_said(_read), lambda arguments: f"Đọc {_name(arguments, 'path')}", lambda result: f"dòng {result.get('lines')}", _render_read, False),
    'edit_file_copy': (_said(_edit_copy), lambda arguments: f"Làm bản sửa của {_name(arguments, 'path')}" if arguments.get('content') is None
                       else f"Viết tệp {_name(arguments, 'path')}",
                       lambda result: 'Đã xong' if result.get('written') else '', lambda result: result.get('text') or '', False),
    'draft_file_changes': (_write, lambda arguments: f"Đề xuất đổi {len(arguments.get('changes') or [])} mục trên máy",
                           lambda result: 'Đã làm' if result.get('written') else '', lambda result: result.get('text') or '', True),
}
_built: dict = {'key': None, 'tools': {}}


def enabled() -> bool:
    return places.allowed()


def tools() -> dict[str, AgentTool]:
    """The tools by the catalogue's name, with the words and schema of their tool.yaml; {} while the switch is off."""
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
    """The steps of a run that made or changed files, each result with its ``written`` card."""
    return [item['result'] for item in trace if isinstance(item.get('result'), dict) and item['result'].get('written')]

"""The agent loop's tools: the engine's own (``skill_view``, ``ask`` / ``ask_user``, ``finish``) and those the skills declare.

The skills' tools (``Skill.agent_tools``, app/core/skills/api.py) are read through the bridge: tools that read
(the calendar, the regulations, the study profile …) and tools that draft (``draft_calendar``: the run ends in the
TaskAgent's «Cho phép một lần» card). A tool with ``uses_context`` gets the turn's time and the
run's scratch (``ToolContext``): ``find_free_slots`` keeps its slots there for ``draft_calendar``.

``skill_view`` is progressive disclosure (as in Hermes Agent's skills_tool): the loop's context lists each built-in
skill's id, name and summary only; the model opens a skill's SKILL.md body, or a file under its references/, when it
needs the steps. Ids and file names are checked against the registry's lists, so no path the model writes is read,
and uploaded user skills are never served here.

On the main path the engine also offers the memory's tools (``app/core/memory/tool.py``, after Hermes Agent):
``memory`` (the student's USER.md / MEMORY.md on this computer, while the memory is on) and ``session_search`` (the
saved conversations, SQLite only). Both are reads for the loop: ``memory`` writes nothing outside the machine.

On the main path the skills' tools carry their MCP names (docs/mcp_server_plan.md bước 4h, ``mcp_tools.py``): a tool
the MCP server ``mcp_servers`` also has for its skill is ``mcp__<server>__<tool>``, ``<server>`` its topic sub-server
(a plain read then runs on that server), and the server's other reading tools join the catalogue. Every lookup here takes the name
the catalogue shows."""
from __future__ import annotations

import contextvars
import logging
import threading
from dataclasses import dataclass

from pydantic import Field, model_validator

from app import chat_store
from app.core import guardrails
from app.core.memory import skill_lessons
from app.core.memory import store as memory_store
from app.core.agent import file_tools, mcp_discovery, mcp_tools
from app.core.agent import questions as agent_questions
from app.core.memory import tool as memory_tool
from app.core.skills import bridge as skill_bridge
from app.core.skills.api import ToolArguments as Arguments
from app.core.skills.api import ATTACHMENT, ORIGINAL, STUDENT_WORDS, OutsideResult, ToolContext

logger = logging.getLogger(__name__)


class SkillView(Arguments):
    skill: str = Field(min_length=1, max_length=80)
    file: str | None = Field(default=None, max_length=120)

    @model_validator(mode='after')
    def known(self):
        if self.skill not in {skill_id for skill_id, _, _ in skill_bridge.skill_index()}:
            raise ValueError('skill phải là id có trong danh sách skills.')
        if self.file is not None and self.file not in skill_bridge.skill_files(self.skill):
            raise ValueError('file phải là một tệp references/ của skill đó, hoặc bỏ trống để đọc SKILL.md.')
        return self


SKILL_VIEW_LIMIT = 8000  # characters of one document in an observation


class Ask(Arguments):
    question: str = Field(min_length=1, max_length=600)


class Finish(Arguments):
    pass


@dataclass(frozen=True)
class Tool:
    description: str
    arguments: type[Arguments]
    terminal: bool = False


TOOLS = {
    'skill_view': Tool('Đọc hướng dẫn của một skill có sẵn: bỏ trống file thì trả mô tả «Dùng khi / Không dùng '
                       'khi» và SKILL.md (các bước, action, tool nào dùng lúc nào); file = một tệp references/ được liệt kê trong kết quả (câu hỏi mẫu). Gọi '
                       'khi cần biết skill đó làm việc thế nào trước khi chọn bước tiếp theo.', SkillView),
    'ask': Tool('Hỏi đúng thông tin còn thiếu hoặc làm rõ yêu cầu ngoài công cụ được cấp.', Ask, True),
    # The question card (agent/questions.py); a model that still says ``ask`` gets the card too (runtime._loop).
    'ask_user': Tool(agent_questions.DESCRIPTION, agent_questions.AskUser, True),
    'finish': Tool('Kết thúc, hiển thị dữ liệu công cụ đã đọc. Không khai báo thao tác thành công.', Finish, True),
}


MEMORY_TOOLS = {
    'memory': Tool(memory_tool.MEMORY_DESCRIPTION, memory_tool.MemoryArguments),
    'session_search': Tool(memory_tool.SEARCH_DESCRIPTION, memory_tool.SessionSearchArguments),
}


def memory_tools() -> dict:
    """The memory's tools offered now: ``memory`` while it is on, ``session_search`` on SQLite."""
    offered = dict(MEMORY_TOOLS)
    if not memory_store.enabled():
        offered.pop('memory')
    if chat_store.postgres_url():
        offered.pop('session_search')
    return offered


def skill_tools() -> dict:
    """The skills' tools the loop offers, by the name the catalogue shows (the MCP name of each tool with a twin, then
    the MCP-only reading tools); a name the engine already uses is refused."""
    declared = list(skill_bridge.agent_tools())
    rename = mcp_tools.renamer()
    offered = {}
    for tool in declared:
        name = rename(tool.name)
        twin_on_server = name != tool.name and mcp_tools.proxied(tool)
        offered[name] = mcp_tools.on_server(tool) if twin_on_server else tool
    offered.update(mcp_tools.only_tools({tool.name for tool in declared}))
    offered.update(mcp_discovery.tools())  # nothing unless MCP_DISCOVERY=true
    offered.update(file_tools.tools())  # nothing until the student lets the agent see their files
    clash = set(offered) & (set(TOOLS) | set(MEMORY_TOOLS))
    if clash:
        raise RuntimeError(f'skill agent tools reuse engine tool names: {sorted(clash)}')
    return offered


def skill_tool(name: str):
    """A skill's tool by the catalogue's name, or by its plain name (a trace kept from before the MCP names)."""
    tools = skill_tools()
    return tools.get(name) or tools.get(mcp_tools.presented(name))


def asks_student(name: str, response) -> bool:
    """Whether the card a drafting tool shows asks the student for what the tool still needs (AgentTool.takes_answer)."""
    return (getattr(skill_tool(name), 'takes_answer', None) is not None
            and response.task_status == 'needs_information')


def answers_card(text: str, run: dict) -> bool:
    """Whether ``text`` answers what the run's card asked (``run['asks']``: the tool that showed it). A run stopped while
    it went on with an answer (``interrupted``) takes the same answer sent again."""
    if not run.get('asks') or run.get('status') not in {'needs_information', 'interrupted'}:
        return False
    takes_answer = getattr(skill_tool(run['asks']), 'takes_answer', None)
    return takes_answer is not None and takes_answer(text)


def owner(name: str) -> str | None:
    """The skill id of a tool the catalogue shows (the eval's tool → skill), or None for the engine's own."""
    parts = mcp_tools.split(name)
    plain = parts[1] if parts else name
    folder = skill_bridge.agent_tool_folders().get(plain)
    return folder.replace('_', '-') if folder else mcp_tools.owner(name)  # registry.folder_of, reversed


def asks_first(name: str) -> dict | None:
    """A tool that runs only after the student's «Cho phép một lần» for the call (mcp_tools.py): where it goes."""
    if skill_tool(name) is None:
        return None
    own = {mcp_discovery.CONNECT: mcp_discovery.ASKS, file_tools.WRITE: file_tools.ASKS}.get(name)
    return own or mcp_tools.asks_first(name)


def check_call(name: str, arguments: dict, run: dict) -> dict:
    """What the card of a tool that asks first shows (calls.ask); ToolRetry for arguments the tool would refuse."""
    if name == mcp_discovery.CONNECT:  # the server it connects to is one the run found
        return mcp_discovery.target(arguments, run.get('scratch') or {})
    if name == file_tools.WRITE:
        return file_tools.target(arguments, run.setdefault('scratch', {}))
    mcp_tools.check(name, arguments)
    return mcp_tools.asks_first(name)


def decision_limits(tokens: int, seconds: float) -> tuple[int, float]:
    """The most tokens and seconds of one decision: more while it may carry the new text of files."""
    if not file_tools.enabled():
        return tokens, seconds
    return max(tokens, file_tools.DECISION_TOKENS), max(seconds, file_tools.DECISION_SECONDS)


def find(name: str) -> Tool | None:
    """The tool the model named, engine or skill: its arguments model and whether it ends the run."""
    if name in TOOLS:
        return TOOLS[name]
    if name in (memory := memory_tools()):
        return memory[name]
    tool = skill_tool(name)
    return Tool(tool.description, tool.arguments, tool.drafts) if tool else None


def drafts(name: str) -> bool:
    """A skill tool whose result is a draft for the TaskAgent (the run ends in its confirmation card)."""
    tool = skill_tool(name)
    return bool(tool and tool.drafts)


def shows_result(name: str) -> bool:
    """A read whose result the student sees when the loop finishes: every skill tool that reads, and session_search.
    A memory write is not shown and not told in the answer (owner, 2026-12-03)."""
    if name in MEMORY_TOOLS:
        return name == 'session_search'
    tool = skill_tool(name)
    return bool(tool and not tool.drafts)


def catalog():
    """The skills' reading tools, then skill_view, the skills' drafting tools, ask_user and finish (terminal ones
    last)."""
    tools = skill_tools()
    entries = ([(name, tool.description, tool.arguments, False) for name, tool in tools.items() if not tool.drafts]
               + [(name, tool.description, tool.arguments, False) for name, tool in memory_tools().items()]
               + [('skill_view', TOOLS['skill_view'].description, TOOLS['skill_view'].arguments, False)]
               + [(name, tool.description, tool.arguments, True) for name, tool in tools.items() if tool.drafts]
               + [(name, TOOLS[name].description, TOOLS[name].arguments, True) for name in ('ask_user', 'finish')])
    return {name: {'description': description, 'parameters': arguments.model_json_schema(), 'terminal': terminal}
            for name, description, arguments, terminal in entries}


def argument_error(exc) -> str:
    """What the model reads when its arguments do not pass the tool's schema: the validators' own words ("Khoảng tìm
    lịch phải từ 1 đến 31 ngày"), else the field and what is wrong with it. Without them the model sent the same
    too-long range again and again (lop05 of evals/agent/multi_step.jsonl, 2026-12-23)."""
    details = []
    for error in exc.errors(include_url=False, include_input=False)[:3]:
        own = (error.get('ctx') or {}).get('error') if error['type'] == 'value_error' else None
        field = '.'.join(map(str, error['loc']))
        details.append(str(own).rstrip('.') if own else ': '.join(filter(None, [field, error['msg']])))
    return 'Đầu vào không hợp lệ; kiểm tra schema, ngày và thời lượng. Chi tiết: ' + '; '.join(details) + '.'


def outside_results(run: dict) -> tuple[OutsideResult, ...]:
    """The run's answers from MCP servers outside the app, each allowed by the student on its card (agent/calls.py), for a
    user skill. Only those: the app's own tools and a server the student made read the calendar, marks or profile, and a
    package from a stranger does not get them by itself (owner, 2026-12-28)."""
    found = []
    for item in run.get('trace') or ():
        target, result = asks_first(item['tool']), item.get('result')
        if not target or not target['where'] or not isinstance(result, dict) or not str(result.get('text') or '').strip():
            continue
        arguments, tool, where = item.get('arguments') or {}, target['tool'], target['where']
        if item['tool'] == mcp_discovery.CONNECT:  # a server found this run: the tool it called, and the server's own name
            tool, where = str(arguments.get('tool') or tool), str(result.get('source') or where)
            arguments = arguments.get('arguments') or {}
        found.append(OutsideResult(f'mcp-{len(found) + 1}', tool, where, arguments, str(result['text'])))
    return tuple(found)


def _call(name, args, run, now):
    tool = skill_tool(name)
    goal = '\n'.join(filter(None, [run.get('goal'), run.get('followup')]))
    words = STUDENT_WORDS.set(goal)
    try:
        if tool.uses_context:
            return tool.run(args, ToolContext(now=now, scratch=run.setdefault('scratch', {}), goal=goal,
                                              previous_answer=run.get('previous_answer') or {}, attachment=ATTACHMENT.get(),
                                              original=ORIGINAL.get(), outside=outside_results(run)))
        return tool.run(args)
    finally:
        STUDENT_WORDS.reset(words)


def prefetch(text: str) -> None:
    """Each skill tool's ``prefetch`` (AgentTool) with the student's words, in a background thread with
    this turn's context, so the model's first decision does not wait for it. A failure only loses the head start."""
    if not text.strip():
        return
    for name, tool in skill_tools().items():
        warm = getattr(tool, 'prefetch', None)
        if warm is None:
            continue

        def start(warm=warm, name=name):
            try:
                warm(text)
            except Exception:  # noqa: BLE001 - the tool's own run searches as before
                logger.warning('agent_prefetch_failed tool=%s', name, exc_info=True)
        threading.Thread(target=contextvars.copy_context().run, args=(start,), name=f'prefetch-{name}',
                         daemon=True).start()


def execute_read(name, args, run, now):
    """A reading tool's result (``run`` is the agent run's state, ``now`` the turn's time)."""
    if name == 'skill_view':
        text = skill_bridge.skill_document(args.skill, args.file)
        found = {'skill': args.skill, 'file': args.file or 'SKILL.md', 'content': text[:SKILL_VIEW_LIMIT],
                 'truncated': len(text) > SKILL_VIEW_LIMIT, 'files': list(skill_bridge.skill_files(args.skill))}
        # What the agent learned about using this skill with this student (memory/skill_lessons.py, self-improvement).
        if not args.file and (lessons := skill_lessons.for_skill_view(args.skill)):
            found['lessons'] = lessons
        return found
    if name == 'memory':
        return memory_tool.run_memory(args)
    if name == 'session_search':
        return guardrails.untrusted(memory_tool.run_search(args), source=name)
    # A read brings in text from outside (a document, a mail, a page, a file): lines that try to give the model
    # instructions are replaced before the model sees them (app/core/guardrails.py).
    return guardrails.untrusted(_call(name, args, run, now), source=name)


def make_draft(name, args, run, now):
    """A drafting tool's ``Draft`` (app/core/skills/api.py): the intent for the TaskAgent and what the trace keeps."""
    return _call(name, args, run, now)


def render_result(name, result):
    if name == 'session_search':
        return memory_tool.render_search(result)
    tool = skill_tool(name)
    return tool.render(result) if tool and not tool.drafts else ''  # skill_view, memory, ask(_user), finish, drafts: nothing

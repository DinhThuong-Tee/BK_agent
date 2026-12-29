"""The contract every built-in skill declares in its own ``app/skill_runtime/<folder>/skill.py`` as ``SKILL``.

``skills/registry.py`` collects the declarations; nothing else needs editing to add a skill. A skill is
plain data plus references to its own code:
- ``id`` and ``handler``; the words (``name`` and ``description``) are not written
  here but in the front matter of the skill's ``SKILL.md``, which the registry reads into these fields;
- ``routes``: keyword matchers that claim a chat message (see ``Stage``); today only a hint for the agent loop;
- ``actions``: the ``Intent.action`` values it owns;
- ``requires``: other skill IDs whose code it uses (checked by tests/structure/test_architecture_imports.py);
- ``agent_tools``: tools the agent loop (app/core/agent/) offers its model: they read, or make a draft (``AgentTool``).
"""
from __future__ import annotations

from contextvars import ContextVar
from dataclasses import dataclass, field
from enum import IntEnum
from types import MappingProxyType
from datetime import datetime
from typing import Any, Callable, Mapping

from pydantic import BaseModel, ConfigDict


class ToolArguments(BaseModel):
    """The arguments of an agent tool: the model's JSON, checked before the tool runs; unknown keys are refused."""
    model_config = ConfigDict(extra='forbid')


@dataclass(frozen=True, slots=True)
class UserFile:
    """A file as it is, not the text read from it (app/core/user_files.py). ``problem``: why its bytes are not here."""
    name: str
    size: int
    data: bytes = b''
    problem: str | None = None


# The student's own words of the run while one of its tools runs ('' for an MCP call): for a draft tool that checks what
# the model chose against them and is also an MCP write tool, so it takes no ToolContext (draft_calendar_change).
STUDENT_WORDS: ContextVar[str] = ContextVar('student_words', default='')
ATTACHMENT: ContextVar[str] = ContextVar('attachment', default='')  # set by agent/runtime.run, for ToolContext.attachment
ORIGINAL: ContextVar[UserFile | None] = ContextVar('original', default=None)  # likewise, for ToolContext.original


@dataclass(frozen=True, slots=True)
class OutsideResult:
    """One answer of an MCP server outside the app in this run: data written by strangers. ``key`` names it ("mcp-1")."""
    key: str
    tool: str
    where: str
    arguments: dict
    text: str


@dataclass(frozen=True, slots=True)
class ToolContext:
    """What a tool with ``uses_context`` gets besides its arguments: the turn's time; ``scratch``, the run's own
    dict that is kept between its steps (across "tiếp tục", and on the main path into the next message's run): the
    slots ``find_free_slots`` found are there for ``draft_calendar``, and a tool keeps only its own keys in it; ``goal``, the student's own words for the run (its
    goal and the latest follow-up), for a tool that hands them on unchanged (``use_user_skill``); ``previous_answer``,
    the ``topic`` and cited ``sources`` of the chat's last regulations answer (``open_request_form``); ``attachment``,
    the text of the file the chat holds ('' without one; ``use_user_skill``); ``original``, that file itself, only for a
    script the student allows on its card (never read or shown to a model by the tool); ``outside``, what the run got from MCP
    servers outside the app (agent/tools.outside_results), never a result with the student's own data."""
    now: datetime
    scratch: dict
    goal: str = ''
    previous_answer: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))
    attachment: str = ''
    original: UserFile | None = None
    outside: tuple[OutsideResult, ...] = ()


class ToolRetry(Exception):
    """The tool refused what the model chose (a slot that is not in the latest result, Google not readable): the
    message goes into the model's observations and the run goes on. Nothing was written."""


class ToolStop(Exception):
    """The tool cannot go on this turn (the calendar changed under the draft): the message is the answer, and the
    run waits for the student. Nothing was written."""


@dataclass(frozen=True, slots=True)
class Draft:
    """What a drafting tool returns, and the run ends on:
    - ``intent``: what the TaskAgent drafts and shows in its card «Cho phép một lần» (a calendar_add, a
      class_register …), checked again before anything is done;
    - or ``response``: a card the skill shows itself (the form card of student-requests, which the student fills and
      which sends only through «Xác nhận gửi»);
    - ``record``: what the run's trace keeps of it (the chosen slots, a count), without the student's other data."""
    intent: Any
    record: dict
    response: Any = None


@dataclass(frozen=True, slots=True)
class AgentTool:
    """A tool a skill offers the agent loop (docs/agent_main_path_plan.md 5b, 5d).

    ``run(arguments)``, or ``run(arguments, context)`` with ``uses_context``, never writes outside the app, so the loop
    may stop between steps and run a step again. It reads and returns data for the model, or, with ``drafts``, returns
    a ``Draft``: the loop ends there and the TaskAgent shows the draft, which goes through «Cho phép một lần» ->
    re-check -> receipt like a typed request. Sending mail is never a tool (mail_send.py prepare -> confirm only).
    - ``arguments``: a ``ToolArguments`` subclass; its JSON schema is what the model sees;
    - ``title(arguments)``: the step's line in the chat, from the arguments the model chose (app/core/progress.py);
    - ``found(result)``: the step's detail: counts and document names only, never the student's own data;
    - ``render(result)``: the text shown when the loop finishes with this result (not used for a draft);
    - ``answer(goal, arguments, attachment)``: on the main path, when the loop finishes after this tool, the skill
      writes the answer itself (a ChatResponse) instead of the agent model: the regulations answer keeps its own
      grounded writer and its sources (plan 5d). ``attachment`` is the text read from the file the chat holds ('' when
      none), data for the answer only. None: the agent model writes it from ``render`` of the results.
    - ``answer_many(goal, calls, attachment, previous)``: used instead of ``answer`` when set. ``calls`` holds the
      arguments of every call of this tool in the run, in order (a question of several parts, one search each);
      ``previous``, the conversation's last question this tool was read for ('' when none; the first question of a chain
      of follow-ups), for a question that goes on from it. None: ``answer`` gets the last call only.
    - ``verbatim``: on the main path, ``render`` of this read is shown to the student as it is (a table read from a
      portal: every row, every number) and the agent model writes only what the goal asks beyond it. A model that
      copied the ctt-sis marks dropped a column and stopped mid-row at its token limit (2026-12-15). Carried to the
      tool's MCP-only twin (app/core/agent/mcp_tools.py) when it is a ``Skill.api_tools`` entry.
    - ``reusable``: the same call made in one of the conversation's last questions gives its kept result instead of
      running again (app/core/agent/read_cache.py): only for data that does not change within the hour (the
      regulations corpus), never for the student's calendar or marks.
    - ``prefetch(text)``: on the main path, called once at the start of a run with the student's words as the model
      sees them, in a background thread while the model makes its first decision, to start the read this tool would
      make for those words (the regulations passages: goal 3b of docs/optimization_goals.md). It must not call a paid
      model or write anything, and ``run`` must give the same result whether or not it ran.
    - ``takes_answer(text)``, with ``drafts``: the tool's card may ask the student for what it still needs (where they
      stand, for the way somewhere). Its response then has ``task_status`` ``needs_information``, the run stays open, and
      the next message goes on with it only when this says that ``text`` answers the card (no model call); any other
      message is a new request. None: the run ends at the card, whatever its status (an email the student edits).
    ``run`` may raise ``ToolRetry`` or ``ToolStop``; any other error stops the run as unavailable.
    """
    name: str
    description: str
    arguments: type[ToolArguments]
    run: Callable[..., Any]
    title: Callable[[dict], str]
    found: Callable[[dict], str] = lambda result: ''
    render: Callable[[dict], str] = lambda result: ''
    answer: Callable[[str, dict, str], Any] | None = None
    answer_many: Callable[[str, list[dict], str, str], Any] | None = None
    verbatim: bool = False
    reusable: bool = False
    prefetch: Callable[[str], None] | None = None
    takes_answer: Callable[[str], bool] | None = None
    uses_context: bool = False
    drafts: bool = False


@dataclass(frozen=True, slots=True)
class AnswerFrame:
    """What the app decides itself in an answer the model writes by a skill's steps (the days and hours of a study plan)."""
    task: str                                      # for the system prompt: what is decided, and how the text refers to it
    data: dict[str, Any]                           # for the data beside ``goal`` and ``results``
    fill: Callable[[str, bool], tuple[str, list[str]]]  # (text, done) → (the text shown, what could not be put in)


class Stage(IntEnum):
    """When a route is tried for a chat message. Lower stages win; ``order`` breaks ties inside a stage.

    Only ``KEYWORD`` routes are run today (app/core/chat/api.py); the other stages name the fixed pipeline
    steps, and registry.validate() refuses a skill route declared at them rather than silently skipping it.
    """
    EXPLICIT = 10      # "/skill …"
    SCOPE = 20         # project chat
    PENDING = 30       # a task is waiting for this session
    KEYWORD = 40       # keyword matchers
    TASK = 50          # TaskAgent
    FALLBACK = 90      # regulations Q&A


@dataclass(frozen=True, slots=True)
class Turn:
    """One chat message as routes see it."""
    question: str
    session_id: str | None = None
    project_id: str | None = None
    has_attachment: bool = False
    # The last regulations question in this chat (TaskAgent.advisory_topic): "Soạn đơn luôn" after "Muốn bảo lưu
    # thì cần giấy tờ gì?" picks its template from it (handoff student-qa → student-requests, T-X-01).
    advisory_topic: str | None = None
    # The sources that regulations answer cited (TaskAgent.advisory_sources, Citation dicts): the form card names
    # them, so the student sees which rule the application rests on.
    advisory_sources: tuple = ()


@dataclass(frozen=True, slots=True)
class Match:
    """A route claiming a message. ``label`` is what scripts/eval_routing_keywords.py reports for it."""
    skill_id: str
    label: str
    data: Mapping[str, Any] = field(default_factory=lambda: MappingProxyType({}))


@dataclass(frozen=True, slots=True)
class Route:
    stage: Stage
    order: int
    match: Callable[[Turn], Match | None]
    respond: Callable[[Turn, Match], Any]  # returns a ChatResponse; required: chat_api calls it directly


@dataclass(frozen=True, slots=True)
class TaskAction:
    """A value of ``Intent.action`` this skill owns.

    ``order`` places it in the prompt's JSON enum. ``method`` is the TaskAgent method that runs it (provided by a
    skill's ``agent_mixin``); None means an engine verb (confirm, resume, cancel, …). ``opens_task=False`` runs it
    without opening a pending draft (reading, connecting).
    """
    name: str
    order: int
    method: str | None = None
    opens_task: bool = True


@dataclass(frozen=True, slots=True)
class Skill:
    id: str
    handler: str                      # catalogue label of the code path ("task-agent", "retrieval", …)
    # Filled by the registry from the skill's SKILL.md front matter.
    name: str = ""
    description: str = ""
    version: str = "1.0.0"
    routes: tuple[Route, ...] = ()
    actions: tuple[TaskAction, ...] = ()
    agent_mixin: type | None = None   # TaskAgent methods and hooks this skill adds (see app/core/tasks/task_agent.py)
    agent_tools: tuple[AgentTool, ...] = ()
    # The skill's reusable read code as an HTTP API: each one is served at POST /v1/tools/<id>/<name> (its arguments are
    # the JSON body) and wrapped by an MCP tool in mcp_servers/<folder>/tools/<name>.yaml (docs/mcp_servers.md). Never a
    # drafting tool (registry.validate): a draft ends in a chat card the student confirms, which an API cannot show.
    api_tools: tuple[AgentTool, ...] = ()
    # Drafting tools also offered as MCP write tools (docs/mcp_plan.md M3): POST /v1/drafts/<id>/<name> drafts in a
    # hidden chat session, and the draft runs only after «Cho phép một lần» on the MCP page, through the same
    # confirmation as the chat card. Each must draft a TaskAgent intent (``Draft.intent``), never a card of its own;
    # mail never (CLAUDE.md).
    draft_api_tools: tuple[AgentTool, ...] = ()
    requires: tuple[str, ...] = ()
    # A skill that is steps over other skills' tools (exam-planning): listed to the agent loop's model although it
    # declares no tool of its own, and once a run opened its SKILL.md the answer model gets those steps too
    # (app/core/agent/answer.py): the answer is a plan made by them, not only what the tools returned.
    agent_guide: bool = False
    # For such a skill: what is wrong with the answer the model wrote by its steps, one Vietnamese sentence each, [] when
    # it is right. ``answer_check(text, goal, trace, earlier, now)``: the student's words, this run's steps and the
    # kept reads of the earlier questions (tool, arguments, result). The answer is then written once more.
    answer_check: Callable[[str, str, list, list, Any], list[str]] | None = None
    # For such a skill: what the app decides itself before that answer is written, or None when there is nothing to
    # decide. ``answer_frame(goal, trace, earlier, now)``, as answer_check. The model's text goes through its ``fill``,
    # also while it is streamed.
    answer_frame: Callable[[str, list, list, Any], AnswerFrame | None] | None = None

    # The text of a Word, PDF, PowerPoint or Excel file, ``document_text(file name, bytes)``, for the agent's ``read_file``
    # of the computer, for the kinds it does not read itself (app/core/agent/file_tools.py). ToolRetry when it cannot be read. One skill declares it.
    document_text: Callable[[str, bytes], str] | None = None

    @property
    def summary(self) -> str:
        """The description's first line: one sentence saying what the skill does (the rest says when to use it)."""
        return self.description.strip().split("\n", 1)[0]

    @property
    def not_for(self) -> str:
        """The description's «Không dùng khi:» list (its "- …" lines, each naming the right skill), or ""."""
        _, found, rest = self.description.partition("\nKhông dùng khi:")
        return "\n".join(line.strip() for line in rest.strip().splitlines() if line.strip()) if found else ""

    def catalogue_entry(self) -> dict[str, object]:
        """What the Skills page shows (the handler label stays server-side)."""
        return {"id": self.id, "version": self.version, "name": self.name, "description": self.summary,
                "activation": [], "enabled": True, "builtin": True}

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal
from uuid import UUID

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator


class RetrievalMode(StrEnum):
    AUTO = "auto"
    LINEAR = "linear"
    HYBRID = "hybrid"
    LOCAL = "local"
    GLOBAL = "global"


# The GraphRAG summary leads: passages are also searched for each of its points, and the answer cites those.
GRAPH_LED_MODES = frozenset({RetrievalMode.LOCAL, RetrievalMode.GLOBAL})


class McpCallAnswer(BaseModel):
    """The student's «Cho phép một lần» / «Từ chối» on an ``mcp_call`` card: the call's id and nonce, so only that one
    call, as the card showed it, is answered (app/core/agent/calls.py)."""
    model_config = ConfigDict(extra="forbid")
    call_id: UUID
    nonce: str = Field(pattern=r"^[0-9a-f]{64}$")
    allow: bool


QuestionType = Literal["single_choice", "multi_choice", "text", "number", "confirm"]
CHOICE_TYPES = ("single_choice", "multi_choice")


class AskOption(BaseModel):
    """One choice of an ``ask_user`` question (app/core/agent/questions.py)."""
    model_config = ConfigDict(extra="forbid")
    label: str = Field(min_length=1, max_length=80)
    description: str | None = Field(default=None, max_length=200)
    recommended: bool = False


class AskQuestion(BaseModel):
    """One question of an ``ask_user`` card. Choice questions have 2–4 options (at most one recommended), and the
    student may always type their own answer («Khác…»); ``min``/``max`` belong to a number question only."""
    model_config = ConfigDict(extra="forbid")
    id: str = Field(pattern=r"^[A-Za-z0-9_-]{1,40}$")
    question: str = Field(min_length=1, max_length=300)
    header: str | None = Field(default=None, max_length=24)
    type: QuestionType = "text"
    options: list[AskOption] = Field(default_factory=list, max_length=4)
    placeholder: str | None = Field(default=None, max_length=80)
    min: float | None = None
    max: float | None = None
    required: bool = True

    @field_validator("options")
    @classmethod
    def _distinct_labels(cls, value: list[AskOption]) -> list[AskOption]:
        if len({option.label.strip().casefold() for option in value}) != len(value):
            raise ValueError("Các lựa chọn phải có label khác nhau.")
        if sum(option.recommended for option in value) > 1:
            raise ValueError("Chỉ một lựa chọn được đánh dấu recommended.")
        return value

    @model_validator(mode="after")
    def _fits_type(self):
        if self.type in CHOICE_TYPES and not 2 <= len(self.options) <= 4:
            raise ValueError("Câu hỏi lựa chọn cần 2–4 options.")
        if self.type not in CHOICE_TYPES and self.options:
            raise ValueError("Chỉ single_choice và multi_choice có options.")
        if (self.min is not None or self.max is not None) and self.type != "number":
            raise ValueError("min/max chỉ dùng cho câu hỏi number.")
        if self.min is not None and self.max is not None and self.min > self.max:
            raise ValueError("min phải nhỏ hơn hoặc bằng max.")
        return self


class QuestionAnswer(BaseModel):
    """The student's answer to one question: ``value`` (an option label, labels, text, a number or yes/no) and/or
    ``other``, the words typed in «Khác…». Neither: not answered (allowed when the question is not required)."""
    model_config = ConfigDict(extra="forbid")
    value: bool | float | str | list[str] | None = None
    other: str | None = Field(default=None, max_length=1_000)


class AskUserAnswer(BaseModel):
    """The student's answer to the agent's ``ask_user`` card: the question card's id, then one answer per question id,
    or ``skipped`` («Bỏ qua»). Checked against the waiting questions before the run goes on
    (app/core/agent/questions.py)."""
    model_config = ConfigDict(extra="forbid")
    question_id: UUID
    answers: dict[str, QuestionAnswer] = Field(default_factory=dict, max_length=4)
    skipped: bool = False


class ChatRequest(BaseModel):
    question: str = Field(min_length=1, max_length=30_000)
    mode: RetrievalMode = RetrievalMode.AUTO
    conversation: list[str] = Field(default_factory=list, max_length=8)

    @field_validator("mode", mode="before")
    @classmethod
    def _always_auto(cls, value):
        # Retrieval mode is not user-selectable: the router picks linear, hybrid, local or global per question.
        # The field stays so older clients that still send it are accepted; their value is ignored.
        return RetrievalMode.AUTO

    @field_validator("question", "conversation", mode="before")
    @classmethod
    def _no_nul(cls, value):
        # PostgreSQL text cannot hold NUL: a pasted NUL failed the turn after it ran (review F133).
        if isinstance(value, str):
            return value.replace("\x00", "")
        if isinstance(value, list):
            return [item.replace("\x00", "") if isinstance(item, str) else item for item in value]
        return value
    session_id: UUID | None = None
    request_id: UUID | None = None
    draft_id: UUID | None = None
    attachment_id: UUID | None = None
    project_id: UUID | None = None
    # A Xác nhận / Hủy button: the control itself, and the draft_hash of the confirm_draft action it came from.
    control: Literal["confirm", "cancel"] | None = None
    draft_hash: str | None = Field(default=None, pattern=r"^[0-9a-f]{64}$")
    # The chat's model picker (docs/model_settings.md): a model id from GET /v1/models/choices, or "auto" for the
    # settings page's models. Saved as the conversation's choice; None leaves the saved choice as it is.
    model: str | None = Field(default=None, max_length=80, pattern=r"^[A-Za-z0-9._-]{1,80}$")
    # The answer to the agent's waiting MCP call (an ``mcp_call`` card's button); the run goes on from it.
    mcp_call: McpCallAnswer | None = None
    # The answer to the agent's waiting question (an ``ask_user`` card's Gửi / Bỏ qua); the run goes on from it.
    ask_user: AskUserAnswer | None = None
    # Sent by the page itself to go on with the waiting work after a sign-in (Google): it runs as typed
    # "tiếp tục" but is saved hidden, so the conversation shows no message the student did not write.
    resume: bool = False


class Citation(BaseModel):
    id: str
    source: str
    section: str
    excerpt: str
    score: float
    article: str | None = None
    retriever: Literal["linear", "hybrid", "elasticsearch", "graph"] = "linear"
    # Readable source for the chat: document title, its official page/PDF, and whether the text was
    # checked against that original (False for the older summary notes).
    source_id: str | None = None
    title: str | None = None
    url: str | None = None
    verified: bool | None = None
    # Where the passage is in that original (app/skill_runtime/student_qa/regulations/source_anchor.py): a link that
    # scrolls to it (a web page's text fragment, a direct PDF's #page=N) and the PDF page; None when not found.
    anchor_url: str | None = None
    page: int | None = None


class RetrievalStatus(BaseModel):
    linear: bool
    graph: bool
    graph_message: str | None = None
    selected_mode: RetrievalMode
    selection_reason: str


class ClosedDraft(BaseModel):
    """What became of the draft this turn closed (app/agent/confirmations.closed_draft): its card in the chat keeps
    the result (allowed at 22:58, cancelled, expired, replaced) instead of a sentence that fits any of them."""
    draft_id: str
    # done / unfinished / unknown: the student allowed it, at ``at``. The others were never allowed: nothing was written.
    status: Literal["done", "unfinished", "unknown", "cancelled", "expired", "replaced"]
    at: str


class ChatResponse(BaseModel):
    answer: str
    citations: list[Citation]
    retrieval: RetrievalStatus
    generated_by: str
    actions: list[dict] = Field(default_factory=list)
    task_status: str | None = None
    # Link policy (review F026). A list: the answer was written by a model, and only these http(s) addresses (the
    # ones in the sources it was given) are clickable; any other address is shown as plain text. None: the reply
    # was composed by the app itself (task replies, form lists from the verified procedures table), so its links
    # stay clickable. A path inside the app ("/connections") is clickable either way.
    links: list[str] | None = None
    closed_draft: ClosedDraft | None = None


# --- Actions a chat answer can carry (the UI renders one card or button per action) -------------------------------
# Internally responses keep actions as dicts; /v1/chat validates them against these models, so the OpenAPI schema
# (and the web client's generated types) list every action type exactly.

class SkillBadge(BaseModel):
    type: Literal["builtin_skill"]
    skill_id: str


class UserSkillBadge(BaseModel):
    type: Literal["user_skill"]
    skill_ids: list[str]


class RequestFormAction(BaseModel):
    type: Literal["student_request_form"]
    template_id: str | None = None


class MessageDraftAction(BaseModel):
    """A free email the agent drafted (compose_message, plan 5h): the card lets the student edit and send it."""
    type: Literal["student_message_draft"]
    to: str = ""
    subject: str
    body: str


class ManagerAction(BaseModel):
    type: Literal["builtin_manager"]
    manager: Literal["projects", "skills", "connections"]


class ConnectGoogleAction(BaseModel):
    type: Literal["connect_google"]
    label: str


class SetupGoogleAction(BaseModel):
    type: Literal["setup_google"]
    url: str
    label: str


class ConfirmDraftAction(BaseModel):
    """Xác nhận / Hủy for a draft. Send control + draft_id + draft_hash back to confirm exactly this draft."""
    type: Literal["confirm_draft"]
    draft_id: str
    expires_at: str
    draft_hash: str | None = None       # absent in answers stored before Phase 5
    confirm_label: str = "Xác nhận"
    danger: bool = False
    # What the draft changes, for the card's summary (app/agent/confirmations.draft_changes): calendar events only.
    changes: list[DraftChange] = Field(default_factory=list)
    # What allowing it writes and where ("Ghi 2 lịch vào lịch trên máy và Google Calendar"), confirmations.effect.
    effect: str | None = None


class DraftChange(BaseModel):
    """One calendar event a draft adds, changes or deletes, as the confirm card lists it (times in local ISO)."""
    op: Literal["add", "update", "delete"]
    title: str
    start: str | None = None
    end: str | None = None
    weekly: bool = False  # a series repeated every week (only its first time is listed)
    until: str | None = None  # a series: its last possible day (local ISO day)
    count: int | None = None  # a series: how many times it takes place, days left out not counted
    was_start: str | None = None  # an edit: when the event was before, given only when its time changes
    was_end: str | None = None


class PendingDraftAction(BaseModel):
    """A draft still waits (for more information or a connection); shown as a reminder, not as buttons."""
    type: Literal["pending_draft"]
    draft_id: str
    expires_at: str | None = None


class QuickReply(BaseModel):
    label: str
    message: str  # sent as the student's next message, exactly as if typed


class QuickRepliesAction(BaseModel):
    """Buttons for the replies an answer asks for ("nhắn “vẫn tạo”"), so the student does not type them
    (app/core/chat/quick_replies.py). Pressing one sends its message; the server handles it as typed text."""
    type: Literal["quick_replies"]
    options: list[QuickReply]


class RouteMapAction(BaseModel):
    """The walking-route image of the wayfinding skill (mcp_servers/services/wayfinding/render.py), drawn on this machine from OSM data;
    ``maps_url`` is only a link the student may open."""
    type: Literal["route_map"]
    image_url: str
    alt: str
    distance_m: int
    minutes: int
    maps_url: str


class TimetableMeeting(BaseModel):
    """One weekly meeting of a class, or of the lecture it goes with (``class_code`` says which)."""
    day: Literal["T2", "T3", "T4", "T5", "T6", "T7", "CN"]
    start: str  # "06:45"
    end: str
    session: str | None = None
    periods: str = ""  # "1-3", numbered within the session as the timetable prints them; empty: a lab, by the clock
    weeks: str = ""  # "22,25-31,33-40"
    room: str = ""
    kind: str = ""
    class_code: str


class TimetableClass(BaseModel):
    class_code: str
    course_code: str = ""
    title: str = ""
    kind: str = ""
    seats: str = ""  # "4/140"; empty: the file does not say
    note: str = ""
    schedule: str = ""
    meetings: list[TimetableMeeting] = Field(default_factory=list)


class TimetableOption(BaseModel):
    class_codes: list[str]
    summary: str = ""


class TimetableOptionsAction(BaseModel):
    """The clash-free class choices of a term, one weekly grid per option turned with ‹ ›
    (mcp_servers/services/academic_registration/timetable_card.py). Read only: nothing is drafted or registered."""
    type: Literal["timetable_options"]
    semester: str = ""
    classes: list[TimetableClass]
    options: list[TimetableOption]  # empty: nothing fits; the card says why (``notes``)
    # What was planned, for the card to plan again around the classes the student keeps («Chọn lớp cố định»):
    # POST /v1/tools/academic-registration/plan_classes. No course codes (an answer stored before): no such button.
    course_codes: list[str] = Field(default_factory=list)
    wishes: str = ""
    cohort: str = ""
    fixed_classes: list[str] = Field(default_factory=list)
    notes: list[str] = Field(default_factory=list)


class RouteOriginPickerAction(BaseModel):
    """The ward base map the wayfinding skill shows when it does not know where the student is: pressing a point (or
    «Vị trí của tôi») sends «Chỉ đường đến <destination> từ <lat>,<lon>». The image is a linear lat/lon projection inside the
    south/west/north/east bounds."""
    type: Literal["route_origin_picker"]
    image_url: str
    south: float
    west: float
    north: float
    east: float
    destination: str
    target_label: str
    target_lat: float
    target_lon: float


class OutsideData(BaseModel):
    """What a tool of an MCP server outside the app answered in this question, shown on the card of a script that may use it."""
    tool: str
    where: str
    text: str


class ScriptRunAction(BaseModel):
    """An uploaded skill asks to run one of its scripts (app/skill_runtime/custom_skills/script_runs.py). Nothing has run:
    «Cho phép một lần» posts the nonce to /v1/skills/script-runs/{plan_id}/run, «Từ chối» to …/decline."""
    type: Literal["script_run"]
    plan_id: str
    nonce: str
    skill_id: str
    skill_name: str
    script: str
    description: str
    input: dict
    command: str | None = None  # a command-line script's exact command; ``input`` then has args, files and stdin
    step: int = 1  # of the question's runs, each with its own card
    max_steps: int = 1
    outside: list[OutsideData] = []
    carried: list[str] = []  # the files of the earlier runs that this one finds in its folder
    scripts_hash: str
    timeout_seconds: int
    expires_at: str


class FileDownloadAction(BaseModel):
    """A file the app builds on this computer for the student to save («Tải tệp lịch học .ics»): ``url`` is one of the
    app's own read-only GET routes (``/v1/…``); the page asks where to save it. Nothing is sent anywhere."""
    type: Literal["file_download"]
    url: str = Field(pattern=r"^/v1/[A-Za-z0-9/_.-]+$", max_length=200)
    filename: str = Field(pattern=r"^[A-Za-z0-9._-]{1,80}$")
    label: str = Field(max_length=120)


class McpConnect(BaseModel):
    """The new server of an ``mcp_call`` card: the agent found it in the public MCP Registry
    (app/core/agent/mcp_discovery.py); allowing the call also keeps it on the MCP page with these tools."""
    registry_name: str = Field(max_length=200)
    url: str = Field(max_length=500)
    tools: list[str] = Field(max_length=10)


class McpCallAction(BaseModel):
    """The agent asks to call one MCP tool that needs the student's word first (a write tool of a server they made, or
    any tool of a server outside the app; app/core/agent/calls.py). Nothing has been sent: «Cho phép một lần» sends a
    chat turn with ``mcp_call`` {call_id, nonce, allow}, and the run goes on from the result."""
    type: Literal["mcp_call"]
    call_id: str
    nonce: str
    server: str
    server_title: str
    tool: str
    description: str = Field(max_length=1_200)
    arguments: dict
    where: str = Field(max_length=255, description="Máy chủ ngoài app nhận dữ liệu; rỗng = API của app trên máy này")
    expires_at: str
    connects: McpConnect | None = Field(None, description="Có khi lời gọi này kết nối một server mới do agent tìm thấy")


class ChangedLine(BaseModel):
    kind: Literal["same", "del", "add", "gap"]
    text: str
    old: int | None = Field(description="Số dòng trong tệp cũ")
    new: int | None = Field(description="Số dòng trong tệp mới")


class FileChangeCount(BaseModel):
    path: str
    action: Literal["edit", "create", "delete", "move"]
    added: int
    removed: int
    to: str | None = Field(None, description="Chỗ mới của tệp được đổi tên hoặc chuyển (move); path là chỗ cũ")
    is_folder: bool = Field(False, description="Đổi tên hoặc chuyển cả thư mục")


class FileChange(FileChangeCount):
    lines: list[ChangedLine] = Field(description="Mọi dòng thêm và bớt; rỗng khi xóa hoặc chuyển cả tệp")
    size: str | None = Field(None, description="Cỡ của tệp sẽ bị xóa; số tệp và cỡ của thư mục được chuyển")


class FileChangesAction(BaseModel):
    """The agent asks to rename, move or delete files of the student's computer (app/core/agent/file_tools.py). Nothing is
    done yet; the card's button answers as an ``mcp_call`` card's does, with the same ``call_id`` and ``nonce``."""
    type: Literal["file_changes"]
    call_id: str
    nonce: str
    folder: str = Field("", description="Chỉ có ở thẻ cũ (trước 2026-12-30): thư mục mà các path nằm trong")
    summary: str
    files: list[FileChange] = Field(min_length=1, max_length=30)
    expires_at: str


class FileChangesDoneAction(BaseModel):
    """What the agent did after the student allowed it; «Hoàn tác» is POST /v1/files/changes/{change_id}/undo."""
    type: Literal["file_changes_done"]
    change_id: str
    folder: str = Field("", description="Chỉ có ở thẻ cũ")
    files: list[FileChangeCount]


class FileCopyAction(BaseModel):
    """An edited copy of a file, or a new file, the agent made in the app's own data (app/core/file_copies.py). The file of
    the computer is as it was: the student looks at the copy in the app and saves it, or drops it."""
    type: Literal["file_copy"]
    copy_id: str
    name: str
    source: str = Field(description="Tệp gốc trên máy; rỗng khi là tệp mới")
    summary: str
    kind: Literal["word", "slides", "sheets", "pdf", "text"]
    added: int
    removed: int


class AllowFilesAction(BaseModel):
    """The student asked for a file of the computer while the switch is off: a button that turns it on (POST /v1/files/on)
    and sends the question again."""
    type: Literal["allow_files"]
    question: str


class AskUserAction(BaseModel):
    """The agent stopped to ask the student 1–4 questions (app/core/agent/questions.py). The card answers with a
    chat turn carrying ``ask_user`` {question_id, answers | skipped}; the run goes on with that answer as the result
    of its ``ask_user`` call. Only one question card waits per conversation."""
    type: Literal["ask_user"]
    question_id: str
    questions: list[AskQuestion] = Field(min_length=1, max_length=4)
    expires_at: str


ChatAction = Annotated[
    SkillBadge | UserSkillBadge | RequestFormAction | MessageDraftAction | ManagerAction | ConnectGoogleAction
    | SetupGoogleAction | ConfirmDraftAction | PendingDraftAction | QuickRepliesAction | RouteMapAction
    | RouteOriginPickerAction | ScriptRunAction | FileDownloadAction | McpCallAction | AskUserAction
    | TimetableOptionsAction | FileChangesAction | FileChangesDoneAction | FileCopyAction | AllowFilesAction,
    Field(discriminator="type"),
]


class TurnStep(BaseModel):
    """One step of a chat turn as the chat shows it (app/core/progress.py): a pipeline step or agent tool
    (tool_call), the draft waiting for Cho phép / Từ chối (approval_request), or the agent's plan (plan)."""
    id: int
    kind: Literal["tool_call", "approval_request", "plan"]
    title: str
    # failed: the agent's tool refused or could not read (its own words in ``detail``); the run went on without it.
    state: Literal["running", "done", "stopped", "waiting", "failed"]
    # What the step found, when known ("5 đoạn từ 2 văn bản", "3 lịch"): counts and names, never the student's data.
    detail: str | None = None
    # How long the step took, only when it took a second or more (progress.SLOW_MS): the chat shows "1,4 giây".
    ms: int | None = None


class ChatResponseOut(ChatResponse):
    """ChatResponse as /v1/chat publishes it: the same fields, with typed actions; ``steps`` only from the stream
    (and in the saved history of a streamed turn)."""
    actions: list[ChatAction] = Field(default_factory=list)
    steps: list[TurnStep] | None = None
    # The source and model that answered, e.g. "Groq · llama-3.3-70b-versatile" (model router; stream only).
    answered_by: str | None = None
    # The turn's trace in Langfuse, only when Langfuse runs on this machine (tracing.trace_url; docs/tracing.md).
    trace_url: str | None = None


class HealthResponse(BaseModel):
    status: str
    documents: int
    graphrag_ready: bool
    search_model: bool  # False: questions are searched by their words alone (app/skill_runtime/student_qa/search_model.py)

"""Conversational task state machine. Models never receive credentials or execute code."""
from __future__ import annotations

import logging
import re
from contextvars import ContextVar
from datetime import date, datetime, timedelta, time
from types import SimpleNamespace
from uuid import UUID, uuid4, uuid5
from pydantic import ValidationError, model_validator

from fastapi import HTTPException

from app import chat_store
from app.agent import confirmations
from app.core import pii
from app.core.chat import quick_replies
from app.core.memory import store as memory_store
from app.core.skills import bridge as skill_bridge
from app.core.tasks import gate as task_gate
from app.core.tasks import intents as task_intents
from app.core.tasks import memory as task_memory
from app.core.tasks.advisory_memory import AdvisoryMemoryMixin
from app.core.tasks.session_locks import session_lock
from app.core import progress
from app.core.progress import report

# What an intent action is, in the student's words, for the step lines (progress.py): "Hiểu là: tạo lịch".
ACTION_WORDS = {
    "advisory": "hỏi quy chế, thủ tục", "clarify": "cần hỏi lại bạn cho rõ", "confirm": "đồng ý bản nháp",
    "cancel": "hủy bản nháp", "resume": "tiếp tục việc đang dở", "calendar_add": "tạo lịch", "calendar_update": "sửa lịch",
    "calendar_list": "đọc lịch", "calendar_delete": "xóa lịch", "course_register": "đăng ký học phần",
    "class_register": "đăng ký hoặc hủy lớp", "google_connect": "kết nối Google", "index_document": "lưu hồ sơ học tập",
    "graph_query": "đọc hồ sơ học tập", "telegram_pair": "ghép Telegram", "agent_run": "việc nhiều bước",
    "tasks_list": "xem các việc đang giữ", "task_switch": "quay lại một việc đang giữ",
}


def action_words(action: str) -> str:
    """An action as the step line names it; an action a new skill adds falls back to that skill's name."""
    if action in ACTION_WORDS:
        return ACTION_WORDS[action]
    owner = skill_bridge.action_owner(action)
    return skill_bridge.skill_name(owner) if owner else action


# The topic of a confirmed draft's note in MEMORY.md (memory_store.TOPICS); another action goes under "Khác".
ACTION_TOPICS = {
    "calendar_add": "Lịch", "calendar_update": "Lịch", "calendar_delete": "Lịch", "course_register": "Đăng ký học phần",
    "class_register": "Đăng ký học phần", "index_document": "Học tập",
}


def remember_done(pending: dict) -> None:
    """A confirmed draft that was carried out becomes a dated note in MEMORY.md at once, in code (owner, 2026-12-14:
    the agent did not know what the student had done): "[Lịch] 14/12/2026: Tạo lịch (2 lịch): Đi làm, Đi học". Only
    names (event titles, class or course codes), never times or grades. Never breaks the turn."""
    try:
        intent = pending.get("intent") or {}
        action = intent.get("action") or ""
        events, registrations = intent.get("events") or [], intent.get("registrations") or []
        title, size = task_step(SimpleNamespace(action=action, events=events, registrations=registrations))
        if action == "index_document" and intent.get("facts"):
            size = f"{len(intent['facts'])} mục"
        names = [str(item.get("title") or "") for item in events] or [
            str(item.get("class_code") or item.get("course_code") or "") for item in registrations]
        names = [name for name in dict.fromkeys(names) if name][:3]
        text = title + (f" ({size})" if size else "") + (": " + ", ".join(names) if names else "")
        memory_store.note_done(ACTION_TOPICS.get(action, "Khác"), text)
    except Exception:  # noqa: BLE001
        logger.warning("could not note the confirmed work in the memory", exc_info=True)


def _main_path() -> bool:
    """AGENT_MAIN_PATH, read where the agent loop reads it (app/core/agent/tools.py), so tests patch one place."""
    from app.core.agent import tools as agent_tools

    return agent_tools.main_path()


def task_step(intent) -> tuple[str, str | None]:
    """The step line of a task and its size: ("Tạo lịch", "2 lịch"), ("Đăng ký hoặc hủy lớp", "3 lớp")."""
    words = action_words(intent.action)
    title = words[:1].upper() + words[1:]
    events, registrations = len(intent.events or []), len(intent.registrations or [])
    size = f"{events} lịch" if events else f"{registrations} lớp/học phần" if registrations else None
    return title, size
from app.core.routing_text import fold
from app.core.clock import LOCAL_TZ
from app.schemas import ChatRequest, ChatResponse, RetrievalMode, RetrievalStatus
from app.core.tasks.intent_schema import Intent
from app.core.tasks.helpers import ChatLesson, event_description, prepare_events, reply
from app.core import clock
from app.core.settings import TURN_TEXT_LIMIT

DEFAULT_CALENDAR_PROVIDER = 'telegram'
# Says how to end the wait: 'hủy' clears the uncertain task once the user has checked the target app (review F020).
UNCERTAIN_TASK = ('Kết quả thao tác trước chưa xác định. Hãy kiểm tra ứng dụng đích trước khi lập lại yêu cầu; mình sẽ '
                  'không tự thực hiện lại. Sau khi kiểm tra, nhắn "hủy" để bỏ theo dõi thao tác này.')
logger = logging.getLogger(__name__)
# An intent built in code (the agent loop's turn, chat/main_path.py; an MCP draft tool); the TaskAgent uses it instead of the intent
# model, and every other step (code evidence, draft, confirmation, receipt) stays the same.
FORCED_INTENT: ContextVar[Intent | None] = ContextVar("forced_intent", default=None)
# False for a turn of a hidden session (an MCP write tool's draft, app/core/mcp/drafts.py): state and receipts are kept
# as for any turn, but no chat message is recorded, so the session never becomes a conversation in the sidebar.
RECORD_MESSAGES: ContextVar[bool] = ContextVar("record_messages", default=True)

# The text the web client sends for a file without words (web/src/chat/Composer.tsx, ATTACHMENT_ONLY_QUESTION).
# The two older strings are kept for a client built before the change; the first one is the current text.
ATTACHMENT_ONLY_QUESTIONS = ("Mình gửi tệp này.", "Hãy xử lý nội dung lịch trong ảnh/tệp.", "Hãy xử lý nội dung lịch trong ảnh.")
ATTACHMENT_ONLY_CLARIFICATION = ("Bạn muốn mình làm gì với tệp này: tóm tắt nội dung, thêm lịch vào lịch nhắc, "
                                 "chọn lớp để đăng ký, hay lưu vào hồ sơ học tập?")


def now_local():
    return clock.now_local()


def credential_refusal(question: str) -> ChatResponse | None:
    """Credential-like messages are neither stored nor forwarded to a language model. chat_api.chat calls this
    before any route (project chat, keyword routes), not only the TaskAgent (review F006)."""
    if re.search(r'\b[0-9]{5,20}:[A-Za-z0-9_-]{20,100}\b', question):
        return reply('Token bot được chủ ứng dụng cấu hình trong .env, không gửi trong chat. Người dùng chỉ kết nối Telegram User ID.', 'needs_information', [{'type': 'connect_telegram'}])
    if pii.mentions_password(question):
        return reply("Hãy nhập thông tin trực tiếp trong cửa sổ đăng nhập do bạn kiểm soát. Không gửi mật khẩu vào chat.", "authentication_required")
    return None


def default_clarification(intent) -> str:
    """The question asked when the intent model wants a clarification but wrote none (review 2026-12-02 f):
    about the topic the request already shows, or neutral; never steering toward calendar or registration."""
    if intent.registrations:
        return "Bạn muốn đăng ký hay hủy lớp nào? Hãy gửi mã lớp (6 chữ số) hoặc mã học phần (như IT1110)."
    if intent.events:
        return "Bạn muốn tạo, sửa hay xóa lịch nào? Hãy nêu rõ việc, ngày và giờ."
    if intent.facts:
        return "Bạn muốn lưu hay xem dữ kiện nào trong hồ sơ học tập? Hãy nêu rõ mã môn và thông tin cần ghi."
    return "Mình chưa rõ bạn muốn mình làm gì, hoặc làm cho việc nào. Bạn nói rõ hơn giúp mình nhé?"


def mark_task_outcome_unknown(state):
    """Preserve a possibly executed task separately from confirmable drafts."""
    pending = state.get('pending')
    if pending:
        pending['confirmed'] = False
        pending['awaiting_confirmation'] = False
        pending['execution_unknown'] = True
        pending['execution_state'] = 'interrupted'
        state['uncertain_task'] = pending
        state['pending'] = None


class TaskAgentCore(AdvisoryMemoryMixin):
    """The task engine. Skill behaviour comes from the mixins the skills declare (Skill.agent_mixin), combined
    into ``TaskAgent`` on first use; actions run the method their TaskAction names.

    Hooks a mixin may define (all are optional and every mixin's version runs):
    - ``before_turn(state, session)``: the session state was just loaded;
    - ``before_intent(intent, state, question, image_text)``: the intent was understood, before evidence checks;
    - ``resume_idle(state)``: "tiếp tục" with no pending draft; return a reply to answer it.
    """

    @property
    def default_calendar_provider(self):
        return DEFAULT_CALENDAR_PROVIDER

    def _hooks(self, name):
        for cls in type(self).__mro__:
            function = cls.__dict__.get(name)
            if function is not None:
                yield function.__get__(self, type(self))

    def _run_hooks(self, name, *args):
        for hook in self._hooks(name):
            hook(*args)

    def add_turn_notices(self, request, result):
        """Append what the skills kept to tell at the next message (hook ``turn_notices(state) -> list[str]``).

        Each hook marks what it told, so a notice appears once. A failing hook never costs the student the answer.
        Replies the answer asks the student to type ("nhắn “vẫn tạo”") become buttons (app/core/chat/quick_replies.py)."""
        if result is None:
            return result
        if not request.session_id:
            quick_replies.attach(result)
            return result
        session = str(request.session_id)
        state = chat_store.get_state(session)
        before = repr(state)
        notes = []
        for hook in self._hooks('turn_notices'):
            try:
                notes.extend(hook(state) or [])
            except Exception:
                logger.exception('turn notice failed')
        if repr(state) != before:
            chat_store.put_state(session, state)
        if notes:
            result.answer = (result.answer or '').rstrip() + '\n\n' + '\n\n'.join(notes)
        quick_replies.attach(result)
        return result

    def _first_hook(self, name, *args):
        for hook in self._hooks(name):
            result = hook(*args)
            if result is not None:
                return result
        return None

    def handle(self, request: ChatRequest) -> ChatResponse | None:
        refused = credential_refusal(request.question)
        if refused is not None:
            return refused
        session = str(request.session_id) if request.session_id else None
        state = chat_store.get_state(session) if session else {"pending": None, "history": [], "listed": []}
        self._run_hooks('before_turn', state, session)
        forced = FORCED_INTENT.get()
        if not forced and not session and not task_intents.is_task(request.question, bool(state.get("pending")), bool(request.attachment_id)):
            return None
        if not session:
            return reply("Để thực hiện tác vụ, hãy dùng giao diện chat hoặc gửi session_id và request_id dạng UUID để giữ tiến trình hội thoại.", "needs_information")
        if not request.request_id:
            return reply("Thiếu request_id; giao diện chat sẽ tự tạo mã để tránh thực hiện lại khi gửi trùng.", "needs_information")
        if not forced and task_gate.answers_without_model(request, state):
            return None  # a plain question in a quiet chat: advisory without an intent-model call (plan item 2.3)
        if (request.project_id and not forced and not request.control and not request.draft_id and not state.get('pending')
                and (state.get('agent_run') or {}).get('status') != 'needs_information'
                and task_intents.explicit_control(request.question) in {'confirm', 'cancel', 'ambiguous'}):
            return None  # "ok"/"vâng" with nothing waiting answers the project advisor's own question (skills review #18)
        with session_lock(session):
            return self._handle(request, session)

    def _handle(self, request, session):
        state = chat_store.get_state(session)
        pending = state.get('pending') or {}
        if pending.get('confirmed') and pending.get('execution_state') in {None, 'running'}:
            mark_task_outcome_unknown(state)
            chat_store.put_state(session, state)
        request_id = str(request.request_id)
        fingerprint = chat_store.request_fingerprint(request)
        previous = chat_store.receipt(session, request_id)
        if previous:
            if previous[0] != fingerprint:
                raise HTTPException(409, "request_id đã được dùng cho nội dung khác.")
            if previous[1]:
                return ChatResponse.model_validate_json(previous[1])
            if state.get('uncertain_task'):
                return reply(UNCERTAIN_TASK, 'interrupted')
            return reply("Yêu cầu này đang được xử lý hoặc đã bị gián đoạn. Hãy kiểm tra tiến trình trước khi thử lại.", "waiting")
        image_text = ""
        attachment = str(request.attachment_id) if request.attachment_id else state.get("attachment_id")
        if attachment:
            image_text = chat_store.attachment_text(session, attachment)
            if image_text is None and request.attachment_id:
                return reply("Ảnh không thuộc cuộc chat này hoặc đã hết hạn sau một giờ. Hãy gửi lại ảnh.", "needs_information")
            if image_text is None:  # the chat's remembered file expired: forget it instead of blocking every turn
                state.pop("attachment_id", None)
                image_text = ""
            else:
                state["attachment_id"] = attachment
            chat_store.put_state(session, state)
        try:
            if request.control:
                intent = Intent(action=request.control)  # the Xác nhận / Hủy button: no model call
            elif FORCED_INTENT.get() is not None:
                intent = FORCED_INTENT.get()  # built in code (main path, MCP drafts): no intent model call
            elif request.attachment_id and request.question.strip() in ATTACHMENT_ONLY_QUESTIONS and not state.get("pending"):
                # A file sent without words: ask what to do instead of guessing a calendar task (skill_specs 7.8 A1).
                intent = Intent(action="clarify", clarification=ATTACHMENT_ONLY_CLARIFICATION)
            else:
                report("Phân tích yêu cầu")
                # Dừng ends the intent model's wait at once: nothing is claimed or written before the checkpoint below.
                intent = progress.interruptible(lambda: task_intents.extract(request.question, state, now_local(), image_text))
                progress.detail("Hiểu là: " + action_words(intent.action))
        except ValidationError as exc:
            if any(error['loc'] and error['loc'][-1] in {'grade', 'minimum_grade'} for error in exc.errors()):
                # skill_specs 7.5 E1 ("Lưu IT1110 điểm E+"): name the scale instead of the generic sentence.
                return reply("Điểm chữ không hợp lệ: thang điểm của trường gồm A+, A, B+, B, C+, C, D+, D, F. "
                             "Chưa ghi gì; hãy gửi lại điểm đúng.", "needs_information")
            return reply("Dữ liệu nhận dạng có ngày/giờ hoặc trường chưa hợp lệ. Hãy gửi lại thông tin đúng bằng văn bản hoặc ảnh rõ hơn; chưa thực hiện tác vụ.", "needs_information")
        except task_intents.IntentUnderstandingUnavailable as exc:
            logger.warning("intent model unavailable: %s", type(exc).__name__)  # review F084: was silent
            busy = state.get('pending') or state.get('uncertain_task')
            if not busy and not task_intents.is_task(request.question) and not task_gate.asks_for_action(request.question):
                # Without the intent model a message that asks nothing of the app (a question, or a statement such as
                # "em rớt môn rồi") is still answered from the regulations, which cite their sources, instead of
                # failing because a classifier is down. A request to act still gets the "try again" reply.
                state['advisory_request'] = {'request_id': request_id, 'question': request.question}
                chat_store.put_state(session, state)
                return None
            kept = ' và vẫn giữ công việc đang chờ' if busy else ''
            failed = reply(f'Bộ hiểu yêu cầu AI đang phản hồi chậm hoặc gặp lỗi. Mình chưa thực hiện thay đổi{kept}; bạn có thể thử lại sau ít phút.', 'unavailable')
            if state.get('pending'):
                # The draft is kept, so the page keeps it too: "chốt"/"hủy" typed next still names it (T-X-04).
                failed.actions.append({'type': 'pending_draft', 'draft_id': state['pending']['id'],
                                       'expires_at': state['pending'].get('expires_at')})
            return failed
        except Exception:
            logger.exception("intent extraction failed")
            return reply("Chưa kết nối được AI để phân tích yêu cầu. Tác vụ chưa được thực hiện; hãy thử lại. Mình giữ nguyên công việc đang chờ.", "unavailable")
        progress.checkpoint()  # Dừng: the request is understood but nothing is claimed or written yet
        control = request.control or task_intents.explicit_control(request.question)
        if intent.action == 'confirm' and control != 'confirm':
            intent = Intent(action='clarify', clarification='Bạn muốn sửa bản nháp hay xác nhận thực hiện?')
        # Replacing a saved fact needs "chốt thay thế" typed, or the "Chốt thay thế" button bound to this draft.
        replace_confirmed = fold(request.question.strip()) == 'chot thay the' or (request.control == 'confirm' and request.draft_hash)
        if intent.action == 'confirm' and (state.get('pending') or {}).get('graph_conflict') and not replace_confirmed:
            intent = Intent(action='clarify', clarification="Dữ kiện mới khác dữ kiện đã lưu. Nhắn 'chốt thay thế' để lưu bản mới và giữ bản cũ trong lịch sử, hoặc 'hủy' để giữ dữ kiện cũ.")
        if intent.action == 'cancel' and control != 'cancel':
            intent = Intent(action='clarify', clarification='Bạn muốn hủy bản nháp hay tiếp tục?')
        if state.get('pending') and re.match(r'^(?:ok|u|vang|dung|xac nhan)\s*[,;]?\s+(?:nhung|ma|khoan)\b',
                                             fold(request.question.strip())):
            if intent.action not in {'calendar_add', 'calendar_update'} or intent.continuation is not True:
                intent = Intent(action='clarify', clarification='Bạn muốn sửa bản nháp hay xác nhận thực hiện?')
        if (intent.action == 'clarify' and not request.control and FORCED_INTENT.get() is None and not image_text
                and not state.get('pending') and not state.get('uncertain_task')
                and task_intents.clarify_offers_rule(request.question, intent.clarification)):
            intent = Intent(action='advisory', query=request.question)
        if intent.action == "advisory":
            state['advisory_request'] = {'request_id': request_id, 'question': intent.query or request.question}
            if not state.get('pending'):
                state.pop('attachment_id', None)  # the answer used the file; nothing waits on it
            chat_store.put_state(session, state)
            return None
        self._run_hooks('before_intent', intent, state, request.question, image_text)
        # Registration codes must have actually appeared in user text or the uploaded data.
        evidence = "\n".join([request.question, image_text, *[turn["text"] for turn in state.get("history", []) if turn["role"] == "user"]]).upper()
        provided_codes = set(state.get("provided_codes", []))
        for item in intent.registrations:
            for field in ("course_code", "class_code"):
                code = getattr(item, field)
                if code:
                    normalized = code.strip().upper()
                    if normalized in provided_codes or re.search(r"(?<![A-Z0-9._-])" + re.escape(normalized) + r"(?![A-Z0-9._-])", evidence):
                        provided_codes.add(normalized)
                    else:
                        setattr(item, field, None)
        # Profile facts too: a course code the student never wrote is dropped, not saved under a made-up label (#44).
        # Codes compare as normalize_code does ("mi-1110" is "MI1110"), in the text with spaces and hyphens removed too.
        # A forced intent's facts were built in code from a read the student asked for (portal_marks.save_intent), not by a model.
        compact = re.sub(r"[\s-]+", "", evidence)
        dropped = [] if FORCED_INTENT.get() is not None else [fact.code for fact in intent.facts
                   if not any(re.search(r"(?<![A-Z0-9._])" + re.escape(re.sub(r"[\s-]+", "", fact.code).upper()) + r"(?![A-Z0-9._])", text)
                              for text in (evidence, compact))]
        if dropped:
            intent.facts = [fact for fact in intent.facts if fact.code not in dropped]
            state["dropped_fact_codes"] = dropped
        state["provided_codes"] = sorted(provided_codes)
        delete_evidence = fold(request.question)
        if intent.all_matches and not re.search(r"(tat ca|toan bo|tat tan tat|xoa het|bo het|huy het|bo sach|xoa sach|ca tuan|ca ngay)", delete_evidence):
            intent.all_matches = False
        claimed, previous = chat_store.claim_receipt(session, request_id, fingerprint)
        if not claimed:
            if previous[0] != fingerprint:
                raise HTTPException(409, "request_id đã được dùng cho nội dung khác.")
            if previous[1]:
                return ChatResponse.model_validate_json(previous[1])
            return reply("Yêu cầu này đang được xử lý hoặc đã bị gián đoạn. Hãy kiểm tra tiến trình trước khi thử lại.", "waiting")
        active_pending_id = (state.get('pending') or {}).get('id')
        confirmed_draft = dict(state.get('pending') or {}) if intent.action == 'confirm' else None
        try:
            pending = state.get('pending') or {}
            expired = False
            # A confirmed draft has no deadline: it may be waiting for a sign-in or part-way done, and dropping it
            # would lose the completed list (review F021). The deadline is for confirming a preview.
            if pending.get('expires_at') and not pending.get('confirmed'):
                try:
                    expires_at = datetime.fromisoformat(pending['expires_at'])
                    expired = expires_at.utcoffset() is None or now_local() >= expires_at
                except (TypeError, ValueError):
                    expired = True
            # Only a message that acts on the old draft is answered with "expired"; a new, unrelated request
            # drops the old draft and runs (review F024).
            # A fragment the model could not read alone ("14h": clarify) answers the old draft too.
            acts_on_draft = expired and (intent.action in {'confirm', 'resume', 'cancel', 'clarify'} or (
                intent.action == (pending.get('intent') or {}).get('action') and intent.continuation is True))
            if expired and not acts_on_draft:
                state['pending'] = None
                expired = False
            if expired:
                state['pending'] = None
                result = reply('Bản nháp đã hết hạn hoặc không còn hợp lệ. Hãy lập lại bản nháp.', 'needs_information')
            elif intent.action == 'agent_run':
                from app.core.agent import runtime as agent_runtime
                # The chat shows "Đang phân tích yêu cầu" while it runs (web/src/chat/Steps.tsx adds "Đang").
                report("Phân tích yêu cầu", progress.quoted(intent.query or request.question))
                result = agent_runtime.run(self, intent, state, session, now_local(), request.question, image_text)
            else:
                report(*task_step(intent))
                result = self.execute(intent, state, session, request.draft_id, request.draft_hash)
        except progress.Stopped:
            # Only the agent loop stops in here, between read-only steps (it restored the state itself): give the
            # request back so "Thử lại" runs it again instead of answering "đang được xử lý".
            chat_store.release_unfinished_receipt(session, request_id, fingerprint)
            raise
        except HTTPException as exc:
            pending = state.get('pending') or {}
            if pending.get('confirmed'):
                mark_task_outcome_unknown(state)
                result = reply(UNCERTAIN_TASK, 'interrupted')
            elif exc.status_code >= 500:
                result = reply('Dịch vụ tạm thời không khả dụng. Hãy thử lại sau.', 'unavailable')
            elif exc.status_code in {401, 403}:
                result = reply('Kết nối chưa được cấp quyền. Hãy kiểm tra đăng nhập và quyền truy cập.', 'waiting')
            elif exc.status_code == 409:
                result = reply('Dữ liệu đã thay đổi hoặc không còn phù hợp. Hãy đọc lại trước khi thử lại.', 'waiting')
            elif exc.status_code == 429:
                result = reply('Dịch vụ đang giới hạn yêu cầu. Hãy chờ rồi thử lại.', 'waiting')
            else:
                result = reply('Không thể xử lý dữ liệu này. Hãy kiểm tra lại yêu cầu.', 'waiting')
        except Exception:
            pending = state.get('pending') or {}
            if pending.get('confirmed'):
                mark_task_outcome_unknown(state)
                result = reply(UNCERTAIN_TASK, 'interrupted')
            else:
                result = reply("Kết nối hoặc ứng dụng đích gặp lỗi. Chưa thể xác nhận tác vụ hoàn tất. Nhắn 'tiếp tục' để kiểm tra; không coi đây là đăng ký hoặc tạo lịch thành công.", "unavailable")
        # The receipt was claimed above: an error past this point must still leave an answer under it, or
        # "thử lại" would get "đang xử lý" forever (review F062). The work may have run, so it is reported as unknown.
        try:
            if (state.get('pending') or {}).get('execution_state') == 'running':
                state['pending']['execution_state'] = 'waiting'
            if result.task_status == 'awaiting_confirmation' and state.get('pending'):
                confirm = confirmations.confirm_action(state['pending'], now_local())
                result.actions.append(confirm)
                result.answer = confirmations.button_wording(result.answer, confirm)
            elif state.get('pending') and (result.task_status in {'needs_information', 'authentication_required', 'setup_required', 'waiting'}
                                           or intent.action in {'tasks_list', 'calendar_list', 'graph_query'}
                                           or (intent.action == 'agent_run' and _main_path())):
                # A read in between ("Các việc đang giữ là gì?") keeps the open draft on the page, so a typed
                # "hủy"/"chốt" after it still names that draft (T-X-04). On the main path every message is an agent
                # run, which keeps the waiting draft (agent/runtime.py): an answer in between keeps it shown too.
                pending = state['pending']
                if pending['id'] != active_pending_id:
                    pending.setdefault('expires_at', (now_local() + timedelta(minutes=15)).isoformat())
                result.actions.append({'type': 'pending_draft', 'draft_id': pending['id'], 'expires_at': pending.get('expires_at')})
            skill_id = skill_bridge.action_owner(intent.action)
            if skill_id:
                result.actions.append({"type": "builtin_skill", "skill_id": skill_id})
            state["history"] = [*state.get("history", [])[-10:], {"role": "user", "text": request.question[:TURN_TEXT_LIMIT]}, {"role": "assistant", "text": result.answer[:TURN_TEXT_LIMIT]}]
            run = state.get('agent_run') or {}
            saved_for_pairing = result.task_status == 'setup_required' and state.get('calendar_saved_waiting_telegram')
            if (result.task_status == 'done' or saved_for_pairing) and run.get('status') == 'drafted' and active_pending_id and run.get('pending_id') == active_pending_id:
                run['status'] = 'completed'
            if result.task_status == "done":
                state.pop("attachment_id", None)
            if result.task_status == 'done' and confirmed_draft:
                remember_done(confirmed_draft)
            chat_store.put_state(session, state)
            saved = progress.with_steps(result.model_dump(mode="json"))  # the steps shown again with the history
            chat_store.put_receipt(session, request_id, fingerprint, saved)
            if RECORD_MESSAGES.get():
                chat_store.record_exchange(session, request_id, request.question, saved, hidden=request.resume)
            return result
        except Exception:
            logger.exception("task turn bookkeeping failed")
            result = reply('Kết quả thao tác chưa xác định do lỗi lưu trạng thái. Hãy kiểm tra ứng dụng đích trước khi lập lại yêu cầu; mình sẽ không tự thực hiện lại.', 'interrupted')
            try:
                saved = chat_store.receipt(session, request_id)
                if not saved or not saved[1]:  # keep a real answer already recorded
                    chat_store.put_receipt(session, request_id, fingerprint, result.model_dump(mode="json"))
            except Exception:
                logger.exception("could not record the receipt")
            return result

    def execute(self, intent, state, session, draft_id=None, draft_hash=None):
        # Only actions a built-in task skill owns are executed; anything else is refused, never guessed.
        if intent.action == 'advisory' or skill_bridge.task_action(intent.action) is None:
            return reply("Tác vụ này chưa có skill tích hợp.", "needs_information")
        return self._execute_task_action(intent, state, session, draft_id, draft_hash)

    def _execute_task_action(self, intent, state, session, draft_id=None, draft_hash=None):
        if intent.action == 'tasks_list':
            tasks = task_memory.context(state)
            if not tasks:
                return reply('Hiện chưa có việc nào đang giữ. Bạn có thể yêu cầu đọc lịch hoặc tạo công việc mới.')
            rows = ['| # | Mã | Việc | Skill | Trạng thái |', '|---|---|---|---|---|']
            for index, item in enumerate(tasks, 1):
                skill = skill_bridge.action_owner(item['action']) or '—'
                label = str(item['label']).replace('|', '\\|').replace('\n', ' ')
                rows.append(f"| {index} | {item['id'][:8]} | {label} | {skill} | {item['status']} |")
            return reply('Các công việc đang giữ:\n' + '\n'.join(rows)
                         + "\nNhắn \"quay lại việc …\" để mở lại một việc; \"chốt\"/\"hủy\" chỉ áp cho việc đang mở.")
        if intent.action == 'task_switch':
            label = task_memory.switch(state, str(intent.target_task_id))
            if not label:
                return reply('Chưa xác định được công việc cần mở lại. Hãy yêu cầu xem các công việc đang giữ.', 'needs_information')
            # Show the step the work stopped at (skill_specs 7.6 task_switch): the owning skill runs again from its
            # checks and draws a fresh preview; the earlier consent was dropped by the switch.
            restored = Intent.model_validate(state['pending']['intent'])
            declared = skill_bridge.task_action(restored.action)
            if declared is None or not declared.method:
                return reply(f'Đã mở lại công việc: {label}. Nhắn tiếp tục để kiểm tra dữ kiện trước khi thực hiện.', 'waiting')
            result = getattr(self, declared.method)(restored, state, session)
            return result.model_copy(update={'answer': f'Đã mở lại công việc: {label}.\n\n{result.answer}'})
        if intent.action == 'agent_run':
            from app.core.agent import runtime as agent_runtime
            return agent_runtime.run(self, intent, state, session, now_local())
        if intent.action == "cancel":
            if not state.get('pending') and state.get('uncertain_task'):
                # "Hủy" after checking the target app ends the wait; nothing is undone or redone (review F020).
                state.pop('uncertain_task', None)
                return reply('Đã bỏ theo dõi thao tác chưa xác định. Mình không hoàn tác hay thực hiện lại; hãy tự kiểm tra kết quả trên ứng dụng đích.')
            if not state.get('pending'):
                return reply('Không có bản nháp đang chờ để hủy.', 'needs_information')
            if not draft_id or str(draft_id) != state['pending'].get('id'):
                return reply('Bản nháp cần hủy đã thay đổi hoặc chưa được chọn. Hãy xem lại bản nháp trước khi hủy.', 'needs_information')
            state["pending"] = None
            if state.get('agent_run'):
                state['agent_run']['status'] = 'cancelled'
            return reply("Đã hủy bản nháp đang chờ. Dữ liệu đã lưu trước đó (lịch, hồ sơ, lớp đã đăng ký) vẫn giữ nguyên.")
        if intent.action == "clarify":
            # The calendar skill's mixin provides the onboarding; without it this is an ordinary clarification
            # instead of an AttributeError (review F039).
            onboarding = getattr(self, 'telegram_onboarding', None)
            if onboarding is not None and fold(intent.clarification or '') == 'ket noi telegram':
                state['awaiting_telegram_id'] = True
                return onboarding()
            if intent._ambiguous_time is not None and len(intent.events) == 1:
                if state.get('pending'):
                    task_memory.archive_pending(state)
                draft = Intent(action='calendar_add', calendar_provider=intent.calendar_provider,
                               events=intent.events, continuation=False)
                state['pending'] = {'id': str(uuid4()), 'intent': draft.model_dump(mode='json'),
                                    'ambiguous_time': list(intent._ambiguous_time)}
                if intent._next_occurrence:
                    state['pending']['next_occurrence'] = True
            # Retain image OCR as data for a follow-up specifying the operation.
            # A clarification may be model-written: no address in it is clickable (review F026).
            return reply(intent.clarification or default_clarification(intent), "needs_information", links=[])
        declared = skill_bridge.task_action(intent.action)
        if declared is not None and declared.method and not declared.opens_task:
            # A skill action that reads or connects without opening a draft (calendar_list, graph_query, …).
            return getattr(self, declared.method)(intent, state, session)
        if intent.action in {'confirm', 'resume'} and state.get('uncertain_task') and not state.get('pending'):
            # An agent run or a skill's idle resume is unrelated work and still continues (review F020).
            hooked = self._first_hook('resume_idle', state) if intent.action == 'resume' else None
            if hooked is not None:
                return hooked
            if intent.action == 'resume' and (state.get('agent_run') or {}).get('status') in {'interrupted', 'paused_limit', 'needs_information', 'awaiting_call'}:
                from app.core.agent import runtime as agent_runtime
                return agent_runtime.run(self, intent, state, session, now_local())
            return reply(UNCERTAIN_TASK, 'interrupted')
        if intent.action == "confirm":
            if not state.get("pending") or not state["pending"].get("awaiting_confirmation"):
                return reply("Hiện không có việc nào đang chờ bạn chốt. Bạn cần mình giúp gì?", "needs_information")
            refused = confirmations.refusal(state['pending'], draft_id, draft_hash, now_local())
            if refused:
                message, dropped = refused
                if dropped:
                    state['pending'] = None
                return reply(message, 'needs_information')
            state["pending"]["confirmed"] = True
            state["pending"]["confirmed_at"] = now_local().isoformat()  # a skill may ask for a fresh look at an old consent
            state["pending"]["execution_state"] = 'running'
            chat_store.put_state(session, state)
            intent = Intent(action="resume")
        if intent.action == "resume":
            if not state.get("pending"):
                hooked = self._first_hook('resume_idle', state)
                if hooked is not None:
                    return hooked
                if (state.get('agent_run') or {}).get('status') in {'interrupted', 'paused_limit', 'needs_information', 'awaiting_call'}:
                    from app.core.agent import runtime as agent_runtime
                    return agent_runtime.run(self, intent, state, session, now_local())
                return reply("Hiện không có tác vụ đang chờ. Bạn muốn mình làm việc gì?", "needs_information")
            intent = Intent.model_validate(state["pending"]["intent"])
            if state['pending'].get('confirmed'):
                state['pending']['execution_state'] = 'running'
                chat_store.put_state(session, state)
        else:
            # New or completed missing-slot intent. Keep task UUID across clarifications.
            old = state.get("pending")
            task_id = old["id"] if old and not old.get('awaiting_confirmation') and old["intent"]["action"] == intent.action and intent.continuation is not False else str(uuid4())
            if old and old['id'] != task_id:
                task_memory.archive_pending(state)
            state["pending"] = {"id": task_id, "intent": intent.model_dump(mode="json")}
            chat_store.put_state(session, state)
        declared = skill_bridge.task_action(intent.action)
        if declared is None or not declared.method:
            return reply("Tác vụ này chưa có skill tích hợp.", "needs_information")
        return getattr(self, declared.method)(intent, state, session)


_assembled: dict[str, object] = {}


def _assemble():
    mixins = skill_bridge.agent_mixins()
    cls = type("TaskAgent", (*mixins, TaskAgentCore), {"__module__": __name__, "__doc__": TaskAgentCore.__doc__})
    missing = sorted({action.method for action in skill_bridge.task_actions() if action.method and not hasattr(cls, action.method)})
    assert not missing, f"TaskAction methods no skill mixin provides: {missing}"
    _assembled["TaskAgent"] = cls
    _assembled["agent"] = cls()


def __getattr__(name):
    """``TaskAgent`` and ``agent`` are built on first use: the skills' mixins come through the registry, which
    imports the skills, which import this module."""
    if name in ("TaskAgent", "agent"):
        if name not in _assembled:
            _assemble()
        return _assembled[name]
    raise AttributeError(f"module {__name__!r} has no attribute {name!r}")

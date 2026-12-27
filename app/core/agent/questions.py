"""Human in the loop: the agent asks the student and goes on with the answer (``ask_user``; docs/ask_user.md).

The model picks ``ask_user`` with 1–4 questions (app/schemas.py AskQuestion: single_choice, multi_choice, text,
number, confirm). The run keeps the question card in its own state (``work['question']``: id, questions, asked_at,
expires_at), keeps its status ``needs_information`` and ends at an ``ask_user`` card. Nothing waits in memory: the
chat state is stored (chat_store, SQLite or PostgreSQL), so a restart loses nothing.

The card's Gửi or «Bỏ qua» sends a chat turn with ``ChatRequest.ask_user`` {question_id, answers | skipped}.
``refusal`` checks it inside the session lock before the turn runs (the question waits in this conversation, has
not expired, every answer fits its question); the main path then continues the run with the answer in ``ANSWER``
(chat/main_path.py). The run takes the question out of its state before anything else (``take``) and records the
answer as the result of its ``ask_user`` call, so a second answer finds nothing to answer and the agent never runs
twice for one question. A message typed instead of answering is the answer (or a new request): the run gets it as
``answered_by_message``. A message after the timeout tells the run the question ``timed_out``.

The last answered cards stay in the chat state (``ANSWERED``), so a reloaded page shows each card as it was:
waiting, or read only with its answer (``for_history``).
"""
from __future__ import annotations

import math
from contextvars import ContextVar
from datetime import datetime, timedelta
from uuid import uuid4

from pydantic import Field, field_validator

from app.core.settings import settings
from app.core.skills.api import ToolArguments
from app.schemas import AskQuestion, AskUserAnswer, QuestionAnswer

ANSWER: ContextVar[dict | None] = ContextVar('ask_user_answer', default=None)
ANSWERED = 'answered_questions'  # chat state: {question_id: {status, answers, at}} of the last cards
KEEP_ANSWERED = 30
TEXT_LIMIT = 1_000

DESCRIPTION = (
    'Dừng lại hỏi sinh viên ngay trong khung chat bằng một thẻ (1–4 câu hỏi), rồi làm tiếp với câu trả lời. Chỉ hỏi '
    'khi thiếu một thông tin thật sự quyết định kết quả, hoặc ngay trước một việc khó hoàn tác mà yêu cầu còn mơ hồ. '
    'Không hỏi điều suy ra được từ goal, recent, observations, «Về sinh viên», hay điều đã có mặc định hợp lý (tối là '
    '18:00–22:00, tuần tới bắt đầu thứ Hai tới…): khi đó tự chọn và nói rõ trong câu trả lời. Gộp các điều cần hỏi vào '
    'MỘT lần gọi. Ưu tiên single_choice với 2–4 options cụ thể (label ngắn, description khi cần, recommended cho lựa '
    'chọn nên chọn); multi_choice khi được chọn nhiều; text, number (min/max) hoặc confirm (có/không) khi không liệt '
    'kê được. Sinh viên luôn gõ được câu trả lời riêng và có thể bỏ qua, nên không thêm option «Khác». header là '
    'nhãn ngắn (≤ 24 ký tự). id là tên ngắn không dấu, khác nhau giữa các câu.'
)


class AskUser(ToolArguments):
    questions: list[AskQuestion] = Field(min_length=1, max_length=4)

    @field_validator('questions')
    @classmethod
    def _distinct_ids(cls, value: list[AskQuestion]) -> list[AskQuestion]:
        if len({question.id for question in value}) != len(value):
            raise ValueError('Mỗi câu hỏi cần một id khác nhau.')
        return value


class Refused(Exception):
    """An ``ask_user`` answer that is not taken: HTTP status and the reason in Vietnamese (chat/api.py)."""

    def __init__(self, status: int, message: str):
        super().__init__(message)
        self.status = status
        self.message = message


NOT_HERE = 'Không có câu hỏi này trong cuộc trò chuyện.'
ALREADY = 'Câu hỏi này đã được trả lời; câu trả lời không được gửi lại.'
CLOSED = 'Câu hỏi này đã đóng (cuộc trò chuyện đã sang việc khác).'
EXPIRED = 'Câu hỏi này đã hết hạn. Hãy nhắn yêu cầu lại hoặc trả lời bằng tin nhắn.'
SKIPPED = ('Sinh viên bỏ qua câu hỏi. Tự chọn mặc định hợp lý cho phần còn thiếu và để câu trả lời nói rõ đã chọn '
           'gì; không hỏi lại câu này.')
BY_MESSAGE = ('Sinh viên không bấm thẻ mà gửi tin nhắn này. Nếu nó trả lời câu hỏi thì dùng làm câu trả lời; nếu là '
              'yêu cầu khác thì bỏ câu hỏi và làm theo tin nhắn, nói rõ hướng đã chọn.')
TIMED_OUT = ('Câu hỏi đã hết hạn trước khi sinh viên trả lời. Nếu tin nhắn mới trả lời câu hỏi thì dùng nó; nếu không, '
             'tự chọn mặc định hợp lý và nói rõ đã chọn gì.')
# With the observation of a tool whose own card asked (AgentTool.takes_answer), for the turn that answers it.
ASKED_BY_TOOL = ('Thẻ của tool này đã hỏi sinh viên điều còn thiếu. followup là câu trả lời: gọi lại tool này, giữ các giá trị '
                 'đã biết ở đây và điền phần còn thiếu theo followup; không hỏi lại điều đã biết. Nếu followup nhờ thêm việc '
                 'khác thì làm cả việc đó.')
NO_ANSWER = 'không trả lời'


def ask(work: dict, args: AskUser, now: datetime) -> dict:
    """Keep the questions in the run and return the ``ask_user`` card (app/schemas.py AskUserAction)."""
    questions = [question.model_dump(mode='json', exclude_none=True) for question in args.questions]
    card = {'id': str(uuid4()), 'questions': questions, 'asked_at': now.isoformat(),
            'expires_at': (now + timedelta(minutes=settings.ask_user_timeout_minutes)).isoformat()}
    work['question'] = card
    return {'type': 'ask_user', 'question_id': card['id'], 'questions': questions, 'expires_at': card['expires_at']}


def text(args: AskUser) -> str:
    """The answer's text: the questions in words, so the transcript and the next turns' context have them."""
    if len(args.questions) == 1:
        return args.questions[0].question
    return 'Mình cần bạn trả lời giúp:\n' + '\n'.join(f'- {question.question}' for question in args.questions)


def waiting(state: dict) -> dict | None:
    """The question card the conversation's run waits on, or None."""
    run = state.get('agent_run') or {}
    return run.get('question') if run.get('status') == 'needs_information' else None


def expired(card: dict, now: datetime) -> bool:
    return now >= datetime.fromisoformat(card['expires_at'])


def refusal(state: dict, answer: AskUserAnswer, now: datetime) -> Refused | None:
    """Why this answer is not taken (None: it is): checked inside the session lock, before the turn runs."""
    card = waiting(state)
    question_id = str(answer.question_id)
    if card is None or card['id'] != question_id:
        if question_id in (state.get(ANSWERED) or {}):
            return Refused(409, ALREADY)
        return Refused(404, NOT_HERE)
    if expired(card, now):
        return Refused(410, EXPIRED)
    if not answer.skipped:
        try:
            normalized(card, answer)
        except ValueError as exc:
            return Refused(422, str(exc))
    return None


def normalized(card: dict, answer: AskUserAnswer) -> list[dict]:
    """Each question with the student's answer, checked against its type; ValueError says what does not fit."""
    questions = [AskQuestion.model_validate(question) for question in card['questions']]
    unknown = set(answer.answers) - {question.id for question in questions}
    if unknown:
        raise ValueError('Câu trả lời cho câu hỏi không có trong thẻ: ' + ', '.join(sorted(unknown)) + '.')
    return [_one(question, answer.answers.get(question.id)) for question in questions]


def _one(question: AskQuestion, given: QuestionAnswer | None) -> dict:
    other = ' '.join((given.other or '').split())[:TEXT_LIMIT] if given else ''
    value = given.value if given else None
    if isinstance(value, str):
        value = value.strip()[:TEXT_LIMIT]
    if value in ('', []):
        value = None
    entry = {'id': question.id, 'question': question.question}
    if value is None and not other:
        if question.required:
            raise ValueError(f'Câu «{question.question}» cần câu trả lời.')
        return {**entry, 'answer': NO_ANSWER}
    labels = [option.label for option in question.options]
    if value is not None:
        if question.type == 'single_choice' and value not in labels:
            raise ValueError(f'Câu «{question.question}»: hãy chọn một lựa chọn có trong thẻ.')
        if question.type == 'multi_choice' and (not isinstance(value, list) or not set(value) <= set(labels)
                                                or len(set(value)) != len(value)):
            raise ValueError(f'Câu «{question.question}»: chỉ chọn các lựa chọn có trong thẻ, mỗi cái một lần.')
        if question.type == 'text' and not isinstance(value, str):
            raise ValueError(f'Câu «{question.question}» cần câu trả lời bằng chữ.')
        if question.type == 'confirm' and not isinstance(value, bool):
            raise ValueError(f'Câu «{question.question}» cần trả lời Đồng ý hoặc Không.')
        if question.type == 'number':
            if isinstance(value, bool) or not isinstance(value, (int, float)) or not math.isfinite(value):
                raise ValueError(f'Câu «{question.question}» cần một số.')
            if (question.min is not None and value < question.min) or (question.max is not None and value > question.max):
                bounds = f'từ {_number(question.min)}' if question.min is not None else ''
                bounds += f' đến {_number(question.max)}' if question.max is not None else ''
                raise ValueError(f'Câu «{question.question}» cần một số {bounds.strip()}.')
            value = int(value) if float(value).is_integer() else value
        if question.type == 'confirm':
            value = 'Đồng ý' if value else 'Không'
        entry['answer'] = value
    if other:
        entry['other'] = other  # «Khác…»: the student's own words
        entry.setdefault('answer', other)
    return entry


def _number(value: float) -> str:
    return str(int(value)) if float(value).is_integer() else str(value)


def stale(work: dict) -> bool:
    """A card answer for a question this run no longer waits on (answered meanwhile, or another run's)."""
    answer = ANSWER.get()
    return answer is not None and (work.get('question') or {}).get('id') != str(answer.get('question_id'))


def take(state: dict, work: dict, now: datetime, typed: str = '') -> tuple[dict | None, dict | None, str]:
    """(the card the run waited on, the result of its ``ask_user`` call, the outcome), or (None, None, '') without
    one. The card leaves the run's state here, whatever the answer, and the answer is kept for the history."""
    card = work.pop('question', None)
    if card is None:
        return None, None, ''
    answer = ANSWER.get()
    answers: dict = {}
    if answer is not None and str(answer.get('question_id')) == card['id']:
        parsed = AskUserAnswer.model_validate(answer)
        if parsed.skipped:
            outcome, result = 'skipped', {'skipped': True, 'instruction': SKIPPED}
        else:
            outcome, result = 'answered', {'answers': normalized(card, parsed)}
            answers = {key: value.model_dump(mode='json', exclude_none=True) for key, value in parsed.answers.items()}
    elif expired(card, now):
        outcome, result = 'timed_out', {'timed_out': True, 'message': typed[:TEXT_LIMIT], 'instruction': TIMED_OUT}
    else:
        outcome, result = 'message', {'answered_by_message': typed[:TEXT_LIMIT], 'instruction': BY_MESSAGE}
    kept = {**(state.get(ANSWERED) or {}), card['id']: {'status': outcome, 'answers': answers, 'at': now.isoformat()}}
    state[ANSWERED] = dict(list(kept.items())[-KEEP_ANSWERED:])
    return card, result, outcome


def wait_seconds(card: dict, now: datetime) -> float:
    return max(0.0, round((now - datetime.fromisoformat(card['asked_at'])).total_seconds(), 1))


def for_history(state: dict, now: datetime) -> dict:
    """What a reloaded chat page needs to show each question card as it is: the one waiting (with whether it has
    expired) and the answers of the last cards."""
    card = waiting(state)
    current = ({'question_id': card['id'], 'expires_at': card['expires_at'], 'expired': expired(card, now)}
               if card else None)
    return {'question': current, 'answered_questions': state.get(ANSWERED) or {}}

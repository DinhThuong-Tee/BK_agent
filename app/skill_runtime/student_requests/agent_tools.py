"""The requests' agent tools (Skill.agent_tools; docs/agent_main_path_plan.md 5d, 5h).

- ``open_request_form``: the form card of an application or email template, the same one the keyword route shows
  (routing.respond); the student fills it in, the tool never fills the fields.
- ``compose_message``: a free email the model drafts (subject, body) on a card the student edits (plan 5h). The
  recipient may be any address, but it is filled in only when the student wrote it in this run's own words (the one
  address there when the model, which sees it masked, gives the mask or nothing) or the verified procedures table holds it; any other address (from a file, a tool result, the model's guess) is dropped
  and the student types it.

Either way an email leaves only through mail_send.py prepare -> «Xác nhận gửi» -> confirm, from the card. These tools
send nothing, write nothing and import no mail module.
"""
from __future__ import annotations

from pydantic import Field, model_validator

from app.core.pii import REDACTED_EMAIL
from app.core.skills.api import AgentTool, Draft, Match, ToolArguments, ToolContext, Turn
from app.core.tasks.helpers import reply
from app.skill_runtime.student_requests import message_rules, procedures, routing, student_requests


def template_ids() -> list[str]:
    try:
        return [template.id for template in procedures.templates()]
    except procedures.ProcedureDataError:
        return []  # the card names the problem when it loads the templates


class RequestForm(ToolArguments):
    template_id: str | None = Field(default=None, min_length=1, max_length=40)
    topic: str = Field(default='', max_length=500)

    @model_validator(mode='after')
    def known(self):
        if self.template_id is not None and self.template_id not in template_ids():
            raise ValueError('template_id phải là một mã mẫu: ' + ', '.join(template_ids())
                             + '; hoặc bỏ trống để app chọn theo topic.')
        return self


def open_request_form(args: RequestForm, context: ToolContext) -> Draft:
    previous = context.previous_answer
    topic = previous.get('topic') or ''
    asked_about = student_requests.template_in(topic) if topic else None
    # "Soạn đơn luôn" after a regulations question: that question names the procedure (T-X-01).
    template = args.template_id or student_requests.template_in(args.topic) or asked_about or ''
    data = {'template_id': template}
    if template and template == asked_about:  # the card names the rule that answer cited
        data.update(topic=topic, sources=tuple(previous.get('sources') or ()))
    response = routing.respond(Turn(question=args.topic), Match('student-requests', f'form:{template}', data))
    return Draft(None, {'template_id': template or None}, response=response)


def title(arguments: dict) -> str:
    label = student_requests.template_title(arguments.get('template_id'))
    return 'Mở mẫu đơn' + (f': {label}' if label else '')


OPEN_REQUEST_FORM = AgentTool(
    name='open_request_form',
    description=('Mở thẻ mẫu đơn/email của Trường để sinh viên tự điền (phúc tra, thôi học, bảo lưu, rút học phần, '
                 'hoãn thi, học phí, học bổng…). template_id là mã mẫu nếu biết, bỏ trống thì app chọn theo topic (lời '
                 'sinh viên). KHÔNG điền hộ, KHÔNG gửi: email chỉ đi khi sinh viên bấm «Xác nhận gửi». Chỉ dùng khi sinh '
                 'viên muốn làm, soạn hay nộp đơn; hỏi cách làm, cách điền, điều kiện hay thủ tục thì tra quy chế '
                 '(search_regulations).'),
    arguments=RequestForm, run=open_request_form, uses_context=True, drafts=True, title=title,
)


class Message(ToolArguments):
    to: str = Field(default='', max_length=message_rules.MAX_ADDRESS)
    subject: str = Field(min_length=1, max_length=message_rules.MAX_SUBJECT)
    body: str = Field(min_length=1, max_length=message_rules.MAX_BODY)


def table_addresses() -> set[str]:
    try:
        return {address.lower() for row in procedures.load_table().procedures for address in row.emails}
    except procedures.ProcedureDataError:
        return set()


def proposed_recipient(to: str, goal: str) -> str:
    """The model's address, kept only when the student wrote it or the table holds it.

    The model never sees the student's addresses: pii.redact_user_data turns them into ``[email đã che]``. So when the
    model leaves ``to`` empty or writes that mark, and the student's own words hold exactly one address, it is that one
    (B3 of docs/thesis_revision_plan.md: before this, every email the student addressed had an empty recipient). With
    several addresses the student picks; the card is editable and nothing leaves before «Xác nhận gửi»."""
    to = to.strip()
    if not to or to.casefold() == REDACTED_EMAIL:
        written = message_rules.addresses_in(goal)
        return next(iter(written)) if len(written) == 1 else ''
    if not message_rules.valid_recipient(to):
        return ''
    known = message_rules.addresses_in(goal) | table_addresses()
    return to if to.lower() in known else ''


def compose_message(args: Message, context: ToolContext) -> Draft:
    to = proposed_recipient(args.to, context.goal)
    subject, body = message_rules.clean_subject(args.subject), message_rules.clean_body(args.body)
    lead = ('Mình đã soạn sẵn email bên dưới. ' if to else
            'Mình đã soạn sẵn email bên dưới; hãy gõ địa chỉ email người nhận. ')
    response = reply(lead + 'Bạn sửa tùy ý, bấm «Xem trước email» để kiểm tra; BK-Agent chỉ gửi khi bạn bấm '
                     '«Xác nhận gửi».', 'needs_information',
                     [{'type': 'student_message_draft', 'to': to, 'subject': subject, 'body': body}])
    # The trace keeps no text of the message: only whether a recipient was filled in and the sizes.
    return Draft(None, {'recipient': bool(to), 'subject_chars': len(subject), 'body_chars': len(body)},
                 response=response)


COMPOSE_MESSAGE = AgentTool(
    name='compose_message',
    description=('Soạn sẵn một email tự do (không theo mẫu đơn) gửi bất kỳ ai (thầy cô, phòng ban, bạn bè, đơn vị ngoài '
                 'Trường): subject và body viết bằng tiếng Việt, lịch sự, ký tên sinh viên nếu đã biết. to chỉ điền khi '
                 'sinh viên tự nêu địa chỉ email; địa chỉ đó bị che thành [email đã che] thì ghi to = "[email đã che]", app điền lại. Mở thẻ để sinh viên sửa; KHÔNG gửi: thư chỉ đi khi sinh viên bấm «Xác nhận gửi». '
                 'Đơn có mẫu (phúc tra, bảo lưu, hoãn thi…) thì dùng open_request_form.'),
    arguments=Message, run=compose_message, uses_context=True, drafts=True,
    title=lambda arguments: 'Soạn sẵn email',
)

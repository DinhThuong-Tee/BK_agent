"""The registration's agent tool (Skill.agent_tools; docs/agent_main_path_plan.md 5d): draft a class or course
registration, or a cancellation, from the codes the student named.

The tool only builds the intent; the TaskAgent's ``registration`` checks the codes, the class table and the
timetable, builds the clash-free selection and its preview, and waits for «Cho phép một lần» before the portal is
touched (as for a typed request). Offered only on the main path (AGENT_MAIN_PATH).
"""
from __future__ import annotations

from typing import Literal

from pydantic import Field, model_validator

from app.core.skills.api import AgentTool, Draft, ToolArguments
from app.core.tasks.intent_schema import Intent

KINDS = {'class': 'class_register', 'course': 'course_register'}


class RegistrationEntry(ToolArguments):
    course_code: str | None = Field(default=None, min_length=1, max_length=30)
    class_code: str | None = Field(default=None, min_length=1, max_length=30)
    title: str | None = Field(default=None, max_length=200)

    @model_validator(mode='after')
    def a_code(self):
        if not (self.course_code or self.class_code):
            raise ValueError('Mỗi mục cần course_code hoặc class_code.')
        return self


class RegistrationDraft(ToolArguments):
    kind: Literal['class', 'course'] = 'class'
    operation: Literal['register', 'cancel'] = 'register'
    semester: str | None = Field(default=None, max_length=40)
    items: list[RegistrationEntry] = Field(default_factory=list, max_length=30)


def draft_registration(args: RegistrationDraft) -> Draft:
    intent = Intent(action=KINDS[args.kind], continuation=False, semester=args.semester,
                    registration_operation=args.operation,
                    registrations=[item.model_dump() for item in args.items])
    return Draft(intent, {'kind': args.kind, 'operation': args.operation, 'semester': args.semester,
                          'items': len(args.items)})


def title(arguments: dict) -> str:
    verb = 'hủy' if arguments.get('operation') == 'cancel' else 'đăng ký'
    noun = 'học phần' if arguments.get('kind') == 'course' else 'lớp'
    count = len(arguments.get('items') or [])
    return f'Lập bản nháp {verb} {noun}' + (f': {count} mục' if count else '')


DRAFT_REGISTRATION = AgentTool(
    name='draft_registration',
    description=('Lập bản nháp đăng ký hoặc hủy lớp (kind=class) / học phần (kind=course) từ mã sinh viên nêu; '
                 'semester dạng 20261 nếu sinh viên nói kỳ. App tự kiểm mã, bảng lớp, trùng giờ rồi hiện bản xem trước '
                 'chờ sinh viên duyệt; KHÔNG đăng ký hay hủy trên QLĐT.'),
    arguments=RegistrationDraft, run=draft_registration, drafts=True, main_path_only=True, title=title,
)

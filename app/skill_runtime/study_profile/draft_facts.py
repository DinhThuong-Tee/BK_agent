"""The study profile's drafting tool (Skill.agent_tools): save what the student said about their own courses.

"Lưu điểm IT1110 của mình là B+", "MI1114 là tiên quyết của MI1124", "kỳ 20261 mình được đăng ký tối đa 18 tín chỉ", or
the rows of a transcript in the attached file. The tool only builds the ``index_document`` intent; the TaskAgent shows
the preview (new, replaced, already saved) and saves after «Cho phép một lần» (task_profile.index_document). Marks read
on ctt-sis have their own tool, ``draft_save_marks``.
"""
from __future__ import annotations

from decimal import Decimal
from typing import get_args

from pydantic import Field, ValidationError

from app.core.skills.api import AgentTool, Draft, ToolArguments, ToolRetry, ToolStop
from app.core.tasks.intent_schema import AcademicFact, Intent

GRADES = next(get_args(option) for option in get_args(AcademicFact.model_fields['grade'].annotation) if get_args(option))
MAX_FACTS = 60


class CourseFact(ToolArguments):
    code: str = Field(min_length=2, max_length=30)
    title: str | None = Field(default=None, max_length=200)
    credits: Decimal | None = Field(default=None, gt=0, le=60)
    grade: str | None = Field(default=None, max_length=8)
    score: Decimal | None = Field(default=None, ge=0, le=10)
    passed: bool | None = None
    prerequisites: list[str] | None = Field(default=None, max_length=20)
    equivalents: list[str] | None = Field(default=None, max_length=20)


class ProfileDraft(ToolArguments):
    facts: list[CourseFact] = Field(default_factory=list, max_length=MAX_FACTS)
    semester: str | None = Field(default=None, max_length=10)
    credit_limit: int | None = Field(default=None, ge=0, le=60)
    used_credits: int | None = Field(default=None, ge=0, le=60)


def draft_profile_facts(args: ProfileDraft) -> Draft:
    if not args.facts and args.credit_limit is None and args.used_credits is None:
        raise ToolRetry('Chưa có dữ kiện nào: điền facts, hoặc credit_limit / used_credits kèm semester.')
    facts, unknown = [], []
    for item in args.facts:
        values = item.model_dump(exclude_none=True)
        if 'grade' in values:
            values['grade'] = values['grade'].strip().upper()
            if values['grade'] not in GRADES:
                unknown.append(f"{item.code.upper()}: “{item.grade}”")
                continue
        if len(values) == 1:
            raise ToolRetry(f'{item.code}: chỉ có mã môn, chưa có dữ kiện để lưu.')
        try:
            facts.append(AcademicFact(**values))
        except ValidationError as error:
            raise ToolRetry(f"{item.code}: {error.errors()[0]['msg']}") from None
    if unknown:  # nothing is saved by halves: the student corrects the grade first
        raise ToolStop('Chưa lập bản nháp vì điểm chữ này không có trong thang điểm: ' + '; '.join(unknown)
                       + '. Điểm chữ hợp lệ: ' + ', '.join(GRADES) + '. Bạn kiểm tra lại giúp mình.')
    intent = Intent(action='index_document', continuation=False, facts=facts, semester=args.semester,
                    credit_limit=args.credit_limit, used_credits=args.used_credits)
    return Draft(intent, {'courses': len(facts), 'semester': args.semester})


def title(arguments: dict) -> str:
    count = len(arguments.get('facts') or [])
    return 'Lập bản nháp lưu hồ sơ học tập' + (f': {count} môn' if count else '')


DRAFT_PROFILE_FACTS = AgentTool(
    name='draft_profile_facts',
    description=('Lập bản nháp lưu vào hồ sơ học tập điều sinh viên tự nêu (hoặc bảng trong tệp gửi kèm) về môn của mình: '
                 'facts (code = mã môn, title, credits, grade = điểm chữ đúng như sinh viên viết, score = điểm thang 10, '
                 'passed, prerequisites = mã các môn tiên quyết của code, equivalents); giới hạn tín chỉ của kỳ: '
                 'semester + credit_limit / used_credits. Chỉ điền trường sinh viên đã nêu, không tự suy ra tín chỉ, điểm hay '
                 'kỳ và không cần hỏi thêm chúng. App hiện bản xem trước chờ duyệt; KHÔNG tự lưu.'),
    arguments=ProfileDraft, run=draft_profile_facts, drafts=True, title=title,
)

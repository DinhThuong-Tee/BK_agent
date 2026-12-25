"""The marks, the per-term summary and the training programme for the user of an agent outside the app:
``POST /v1/guest-portal/gpa``, ``/marks`` and ``/program``, called by the MCP tools ``get_gpa``, ``get_marks`` and
``get_program`` when the caller is not the app's own agent.

The parsers and tables are those of the student's own reads; the window, its sign-in and the wait are
``guest_portal``'s. What the student's reads do besides (keep the reading for a draft, fall back to the grades saved in
the study profile) does not happen here."""
from __future__ import annotations

from fastapi import APIRouter, Depends

from app.core.http_guard import require_local_json
from app.skill_runtime.academic_progress import portal, portal_marks, portal_program
from app.skill_runtime.academic_registration import guest_portal

router = APIRouter(prefix="/v1/guest-portal", tags=["guest portal"], include_in_schema=False,
                   dependencies=[Depends(require_local_json)])


def _gpa(result: dict) -> str:
    terms = portal.parse(result.get("body") or "")
    return portal.render(terms) if terms else "Cổng QLĐT chưa có học kỳ nào trong bảng điểm tổng hợp của tài khoản này."


def _marks(result: dict) -> str:
    attempts, skipped = portal_marks.parse(result.get("records"))
    return portal_marks.render(attempts, skipped, hint="") if attempts else "Trang điểm ctt-sis chưa có môn nào."


def _program(result: dict) -> str:
    courses, skipped = portal_program.parse(result.get("records"))
    if not courses:
        return "Trang chương trình đào tạo ctt-sis chưa có môn nào."
    return portal_program.render(courses, portal_program.groups(result.get("groups")), skipped)


@router.post("/gpa")
def gpa() -> dict:
    return guest_portal.answer("aggregate_result", _gpa)


@router.post("/marks")
def marks() -> dict:
    return guest_portal.answer("course_marks", _marks)


@router.post("/program")
def program() -> dict:
    return guest_portal.answer("program", _program)

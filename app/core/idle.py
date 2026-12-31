"""Whether the app has something in hand. Asked before it closes itself for a new version while it sits in the tray
(desktop/quiet_update.py): what is lost or cut short by closing keeps it open. The window's own part (is it open, an answer
not read yet, text not sent) is the shell's to know."""
from __future__ import annotations

from app.core import entry
from app.core.chat import api as chat_api
from app.core.mcp import approvals
from app.core.memory import dreaming
from app.core.models import ollama
from app.skill_runtime.academic_registration import task_registration
from app.skill_runtime.document_reader import ocr_tool
from app.skill_runtime.student_qa import search_model
from app.skill_runtime.student_qa.school_updates import service as school_updates


def busy() -> str | None:
    """What it is, for the log; None: nothing."""
    found = {
        "an answer": chat_api.RUNNING, "a call that waits for the student": approvals.waiting(), "a request": entry.in_flight(),
        "a page of the school": task_registration.portal_open(), "a download": search_model.running() or ocr_tool.running() or ollama.running(),
        "documents to add": any(job["state"] in ("waiting", "reading") for job in list(school_updates.jobs.values())),
        "the memory": dreaming.running()}
    return next((name for name, there in found.items() if there), None)

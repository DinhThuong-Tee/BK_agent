"""The work folder on the page (docs/work_folder.md): which one, choose or give up, the changes made in it, «Hoàn tác».

Everything that changes something needs the student's click on the app's own page (``require_page_click``). No route takes a
path: ``choose`` opens Windows' dialog in the app (folder_picker.py), so another program cannot point the agent at a
folder, and none writes a file except ``undo``, which only puts back what the app kept."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import file_changes, folder_picker
from app.core.http_guard import require_page_click
from mcp_servers.services.work_folder import folder

router = APIRouter()


class ChangedFile(BaseModel):
    path: str
    action: Literal["edit", "create", "delete", "move"]
    added: int
    removed: int
    to: str | None = None  # the new place of a moved file
    is_folder: bool = False


class ChangeSet(BaseModel):
    id: str
    at: float
    folder: str
    summary: str
    state: Literal["writing", "done", "undone"]
    files: list[ChangedFile]


class WorkFolder(BaseModel):
    folder: str | None
    problem: str | None  # why the chosen folder cannot be used now
    can_choose: bool     # the app's window is there to open the dialog
    changes: list[ChangeSet]


class Chosen(BaseModel):
    path: str
    error: str


def _state() -> dict:
    path, problem = folder.chosen(), None
    if path is not None:
        try:
            folder.current()
        except folder.Unavailable as failure:
            problem = str(failure)
    return {"folder": path, "problem": problem, "can_choose": folder_picker.available(), "changes": file_changes.recent()}


@router.get("/v1/work-folder", response_model=WorkFolder)
def work_folder() -> dict:
    return _state()


@router.post("/v1/work-folder/choose", response_model=Chosen, dependencies=[Depends(require_page_click)])
def choose_folder() -> dict:
    """Waits until the student closes the dialog."""
    try:
        return folder_picker.pick()
    except folder_picker.Unavailable as failure:
        raise HTTPException(409, str(failure)) from None


@router.post("/v1/work-folder/clear", response_model=WorkFolder, dependencies=[Depends(require_page_click)])
def clear_folder() -> dict:
    folder.clear()
    return _state()


@router.post("/v1/work-folder/changes/{change_id}/undo", response_model=ChangeSet, dependencies=[Depends(require_page_click)])
def undo_changes(change_id: str) -> dict:
    try:
        return file_changes.undo(change_id)
    except KeyError:
        raise HTTPException(404, "Không còn giữ bản cũ của lần sửa này.") from None
    except file_changes.ChangeError as failure:
        raise HTTPException(409, str(failure)) from None

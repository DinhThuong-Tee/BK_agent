"""The files of the computer on the page (docs/computer_files.md): the switch, what the agent moved or deleted («Hoàn tác»), and
the edited copies: looked at page by page, saved or dropped.

What changes something needs the student's click on the app's own page (``require_page_click``). No route takes a path of
the computer, and none writes a file of the student except ``undo``, which only puts back what the app kept. A copy is
saved through the window's Save dialog (desktop/bridge.py ``save_copy``)."""
from __future__ import annotations

from typing import Literal
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException, Query, Response
from pydantic import BaseModel

from app.core import file_changes, file_copies
from app.core.http_guard import require_page_click
from app.schemas import ChangedLine, FileChangeCount
from mcp_servers.services.computer_files import places

router = APIRouter()
Side = Literal["new", "old"]
NO_PAGE = "Không có trang này."


class ChangeSet(BaseModel):
    id: str
    at: float
    summary: str
    state: Literal["writing", "done", "undone"]
    files: list[FileChangeCount]


class FileCopy(BaseModel):
    id: str
    at: float
    name: str
    source: str  # the file of the computer it was made from; "" for a new file
    summary: str
    kind: Literal["word", "slides", "sheets", "pdf", "text"]
    added: int
    removed: int
    size: int


class FileCopyDetails(FileCopy):
    lines: list[ChangedLine]
    cut: bool  # more changed lines than are kept


class FileCopyView(BaseModel):
    pages: int
    text: str  # when there are no pages to show
    note: str


class ComputerFiles(BaseModel):
    on: bool
    drives: list[str]
    changes: list[ChangeSet]
    copies: list[FileCopy]


def _state() -> dict:
    return {"on": places.allowed(), "drives": places.drives(), "changes": file_changes.recent(), "copies": file_copies.recent()}


@router.get("/v1/files", response_model=ComputerFiles)
def computer_files() -> dict:
    return _state()


@router.post("/v1/files/on", response_model=ComputerFiles, dependencies=[Depends(require_page_click)])
def allow_files() -> dict:
    places.switch(True)
    return _state()


@router.post("/v1/files/off", response_model=ComputerFiles, dependencies=[Depends(require_page_click)])
def close_files() -> dict:
    places.switch(False)
    return _state()


@router.post("/v1/files/changes/{change_id}/undo", response_model=ChangeSet, dependencies=[Depends(require_page_click)])
def undo_changes(change_id: str) -> dict:
    try:
        return file_changes.undo(change_id)
    except KeyError:
        raise HTTPException(404, "Không còn giữ bản cũ của lần này.") from None
    except file_changes.ChangeError as failure:
        raise HTTPException(409, str(failure)) from None


def _gone() -> HTTPException:
    return HTTPException(404, file_copies.GONE)


@router.get("/v1/files/copies/{copy_id}", response_model=FileCopyDetails)
def file_copy(copy_id: str) -> dict:
    try:
        return file_copies.info(copy_id)
    except KeyError:
        raise _gone() from None


@router.get("/v1/files/copies/{copy_id}/view", response_model=FileCopyView)
def file_copy_view(copy_id: str, side: Side = "new") -> dict:
    """How to show one side. May wait for Microsoft Office on this computer, the first time."""
    try:
        return file_copies.view(copy_id, side)
    except KeyError:
        raise _gone() from None


@router.get("/v1/files/copies/{copy_id}/pages/{number}", response_class=Response)
def file_copy_page(copy_id: str, number: int, side: Side = "new", width: int = Query(1200, ge=200, le=2400)) -> Response:
    """One page as a PNG, from 0."""
    try:
        picture = file_copies.page(copy_id, side, number, width)
    except KeyError:
        raise _gone() from None
    except IndexError:
        raise HTTPException(404, NO_PAGE) from None
    return Response(picture, media_type="image/png", headers={"Cache-Control": "private, max-age=3600"})  # a copy never changes


@router.get("/v1/files/copies/{copy_id}/download", response_class=Response)
def file_copy_download(copy_id: str) -> Response:
    try:
        name, content = file_copies.info(copy_id)["name"], file_copies.data(copy_id)
    except KeyError:
        raise _gone() from None
    return Response(content, media_type="application/octet-stream",
                    headers={"Content-Disposition": f"attachment; filename*=UTF-8''{quote(name, safe='')}", "X-Content-Type-Options": "nosniff"})


@router.post("/v1/files/copies/{copy_id}/discard", response_model=ComputerFiles, dependencies=[Depends(require_page_click)])
def discard_file_copy(copy_id: str) -> dict:
    try:
        file_copies.discard(copy_id)
    except KeyError:
        pass  # dropped already
    return _state()

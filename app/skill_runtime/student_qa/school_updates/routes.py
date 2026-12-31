"""``/v1/school-updates``: the page «Văn bản mới». Only the app's own page reaches it, and only a click adds a document."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from app.core.http_guard import require_local_json, require_loopback_origin, require_page_click
from app.skill_runtime.student_qa.school_updates import service, store, web

router = APIRouter(tags=["school-updates"], prefix="/v1/school-updates")


class SchoolItem(BaseModel):
    url: str
    title: str
    source: str
    date: str
    status: Literal["", "added", "official"]
    id: str | None = None
    new: bool = False


class UnreadFile(BaseModel):
    name: str
    url: str
    why: str


class AddedDocument(BaseModel):
    id: str
    url: str
    title: str
    date: str = ""
    added: str = ""
    scanned: bool = False
    attachments: list[str] = []  # the files read with it
    unread: list[UnreadFile] = []  # the files that could not be read
    old: bool = False  # added before the app read every attached file


class SchoolJob(BaseModel):
    url: str
    title: str
    state: Literal["waiting", "reading", "failed"]
    message: str


class SchoolUpdates(BaseModel):
    auto: bool
    checked_at: float | None
    items: list[SchoolItem]
    added: list[AddedDocument]
    jobs: list[SchoolJob]
    errors: list[str]
    dropped: list[str]


class SchoolAttachment(BaseModel):
    url: str
    name: str


class SchoolPreview(BaseModel):
    url: str
    title: str
    date: str
    is_pdf: bool
    text: str
    attachments: list[SchoolAttachment]
    added: bool  # in the student's corpus already
    chosen: list[str]  # the attachments to tick: all, but what the student left out before


class Address(BaseModel):
    url: str = Field(min_length=8, max_length=1000)


class Addition(Address):
    title: str = Field("", max_length=300)
    attachments: list[str] | None = Field(None, max_length=20)  # None: every file of the page


class Removal(BaseModel):
    id: str = Field(max_length=40)


class Switch(BaseModel):
    auto: bool


@router.get("", response_model=SchoolUpdates)
def school_updates(request: Request):
    require_loopback_origin(request)
    return service.state()


@router.post("/check", response_model=SchoolUpdates)
def check_now(request: Request):
    require_local_json(request)
    service.check()
    return service.state()


@router.post("/preview", response_model=SchoolPreview)
def preview(body: Address, request: Request):
    require_local_json(request)
    try:
        return service.preview(body.url)
    except web.Refused as refused:
        raise HTTPException(422, str(refused)) from None


@router.post("/add", response_model=SchoolUpdates)
def add(body: Addition, request: Request):
    require_page_click(request)
    try:
        service.add(body.url, body.attachments, body.title)
    except web.Refused as refused:
        raise HTTPException(422, str(refused)) from None
    return service.state()


@router.post("/remove", response_model=SchoolUpdates)
def remove(body: Removal, request: Request):
    require_page_click(request)
    if not store.remove(body.id):
        raise HTTPException(404, "Văn bản này không còn trong kho của bạn.")
    return service.state()


@router.post("/dismiss", response_model=SchoolUpdates)
def dismiss(body: Address, request: Request):
    require_local_json(request)
    service.dismiss(body.url)
    return service.state()


@router.post("/stop", response_model=SchoolUpdates)
def stop(request: Request):
    require_local_json(request)
    service.stop_waiting()
    return service.state()


@router.put("/settings", response_model=SchoolUpdates)
def settings(body: Switch, request: Request):
    require_local_json(request)
    service.set_auto(body.auto)
    return service.state()

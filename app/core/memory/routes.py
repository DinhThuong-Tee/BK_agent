"""The «Bộ nhớ» API of the «Cá nhân hóa» page (app/core/memory/store.py). Every write needs the app's own page."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.memory import store
from app.db.repositories import project_store

router = APIRouter(prefix="/v1/memory", tags=["memory"])


class MemorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    review_every: int = Field(default=1, ge=0, le=100)  # 0: no background review


class MemoryEntries(BaseModel):
    model_config = ConfigDict(extra="forbid")
    entries: list[str] = Field(default_factory=list, max_length=200)


class Decision(BaseModel):
    model_config = ConfigDict(extra="forbid")
    approve: bool


def _state() -> dict:
    settings = store.config()
    return {"enabled": settings["enabled"], "review_every": settings["review_every"],
            "stores": {target: {"entries": store.entries(target), "usage": store.usage(target),
                                "limit": store.limit(target)} for target in store.FILES},
            "projects": [{"id": project_id, "name": name, "entries": store.entries(store.project_target(project_id)),
                          "usage": store.usage(store.project_target(project_id)),
                          "limit": store.limit(store.project_target(project_id))}
                         for project_id, name in project_store.project_names()
                         if store.valid_target(store.project_target(project_id))],
            "pending": store.pending()}


@router.get("", dependencies=[Depends(require_loopback_origin)])
def get_memory() -> dict:
    return _state()


@router.put("/settings", dependencies=[Depends(require_local_json)])
def put_settings(payload: MemorySettings) -> dict:
    store.save_config(enabled=payload.enabled, review_every=payload.review_every)
    return _state()


@router.put("/{target}", dependencies=[Depends(require_local_json)])
def put_entries(target: Literal["user", "memory"], payload: MemoryEntries) -> dict:
    result = store.replace_all(target, payload.entries)
    if not result.get("success"):
        raise HTTPException(422, result["error"])
    return _state()


@router.put("/project/{project_id}", dependencies=[Depends(require_local_json)])
def put_project_entries(project_id: str, payload: MemoryEntries) -> dict:
    """A project's own notes (store.PROJECT_PREFIX), as the page edits them; only for a project that exists."""
    if not store.valid_target(store.project_target(project_id)) or project_store.get_project(project_id) is None:
        raise HTTPException(404, "Không tìm thấy dự án học tập.")
    result = store.replace_all(store.project_target(project_id), payload.entries)
    if not result.get("success"):
        raise HTTPException(422, result["error"])
    return _state()


@router.post("/pending/{item_id}", dependencies=[Depends(require_local_json)])
def decide_pending(item_id: str, payload: Decision) -> dict:
    result = store.resolve_pending(item_id, payload.approve)
    if not result.get("success"):
        raise HTTPException(409, result["error"])
    return _state()

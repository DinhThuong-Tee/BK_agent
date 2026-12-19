"""The «Bộ nhớ» API of the «Cá nhân hóa» page (app/core/memory/store.py). Every write needs the app's own page.

Besides the two stores: the Dream Diary and «Mơ ngay» (memory/dreaming.py), the skills' lessons and their proposals
(memory/skill_lessons.py), and the latest guardrail blocks (app/core/guardrails.py; kinds only, never text)."""
from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, ConfigDict, Field

from app.core.http_guard import require_local_json, require_loopback_origin
from app.core import guardrails
from app.core.memory import dreaming, skill_lessons, store
from app.core.skills import bridge as skill_bridge
from app.db.repositories import project_store

router = APIRouter(prefix="/v1/memory", tags=["memory"])


class MemorySettings(BaseModel):
    model_config = ConfigDict(extra="forbid")
    enabled: bool
    review_every: int = Field(default=1, ge=0, le=100)  # 0: no background review
    skill_learning: bool | None = None  # None: unchanged
    dreaming: bool | None = None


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
            "pending": store.pending(),
            "skill_learning": settings["skill_learning"], "dreaming": settings["dreaming"],
            "skills": _skills(),
            "dreams": {**dreaming.state(), "diary": dreaming.diary()},
            "guardrails": guardrails.recent_events()[:10]}


def _skills() -> dict:
    """The lessons of every skill that has some, with the skill's name, and the proposals waiting for the student."""
    try:
        names = {skill_id: name for skill_id, name, _ in skill_bridge.skill_index()}
    except Exception:  # noqa: BLE001 - the page still shows the rest
        names = {}
    return {"lessons": [{"skill": skill, "name": names.get(skill, skill), "entries": entries,
                         "usage": f"{skill_lessons.size(entries):,}/{skill_lessons.LIMIT:,}"}
                        for skill, entries in skill_lessons.all_lessons().items()],
            "pending": [{**item, "name": names.get(item.get("skill"), item.get("skill"))}
                        for item in skill_lessons.pending()]}


@router.get("", dependencies=[Depends(require_loopback_origin)])
def get_memory() -> dict:
    return _state()


@router.put("/settings", dependencies=[Depends(require_local_json)])
def put_settings(payload: MemorySettings) -> dict:
    extra = {key: value for key, value in (("skill_learning", payload.skill_learning), ("dreaming", payload.dreaming))
             if value is not None}
    store.save_config(enabled=payload.enabled, review_every=payload.review_every, **extra)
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


@router.post("/dream", dependencies=[Depends(require_local_json)])
def dream_now() -> dict:
    """«Mơ ngay»: one dreaming sweep now (one model call), whatever the idle time; the page shows the diary after."""
    result = dreaming.dream(force=True)
    if result.get("status") == "off":
        raise HTTPException(409, "Bộ nhớ hoặc dreaming đang tắt.")
    if result.get("status") == "running":
        raise HTTPException(409, "Đang mơ rồi; chờ một lát.")
    return {**_state(), "dream": result}


@router.put("/skills/{skill}", dependencies=[Depends(require_local_json)])
def put_skill_lessons(skill: str, payload: MemoryEntries) -> dict:
    result = skill_lessons.replace_all(skill, payload.entries)
    if not result.get("success"):
        raise HTTPException(422, result["error"])
    return _state()


@router.post("/skills/pending/{item_id}", dependencies=[Depends(require_local_json)])
def decide_skill_pending(item_id: str, payload: Decision) -> dict:
    result = skill_lessons.resolve_pending(item_id, payload.approve)
    if not result.get("success"):
        raise HTTPException(409, result["error"])
    return _state()

"""The version of the app run from the repo, for the page «Ứng dụng»: ``/v1/app/source``. The packaged app has
release.json for this (app/core/about.py, app/core/updates/); here the same facts come from scripts/release/ and git.

This copy never updates itself: it is the folder the owner works in. ``check`` asks, only when the button is pressed, which
version is published, by the same signed file the packaged app reads (updates/feed.py), and the page says what to run.
"""
from __future__ import annotations

import json
import logging
import subprocess
from datetime import datetime

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel

from app.core import paths
from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.updates import feed

logger = logging.getLogger(__name__)
router = APIRouter(prefix="/v1/app/source", tags=["app"])
RELEASE = paths.PROGRAM / "scripts" / "release"
NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


class SourceCopy(BaseModel):
    version: str | None
    corpus: str | None
    commit: str | None  # what the folder holds now
    committed_at: datetime | None
    news: str  # what is new in ``version``, for the student


class Published(BaseModel):
    version: str
    newer: bool  # than the version of this folder
    notes: str


def _versions() -> dict:
    try:
        found = json.loads((RELEASE / "version.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return found if isinstance(found, dict) else {}


def _news(version: str | None) -> str:
    """The part of whats_new.md about ``version`` (scripts/release/publish.py ``news``)."""
    try:
        parts = (RELEASE / "whats_new.md").read_text(encoding="utf-8").split("\n## ")[1:]
    except OSError:
        return ""
    return next((body.strip() for title, _, body in (part.partition("\n") for part in parts) if title.strip() == version), "")


def _commit() -> tuple[str | None, datetime | None]:
    try:
        said = subprocess.run(["git", "log", "-1", "--format=%h %cI"], cwd=paths.PROGRAM, capture_output=True, text=True, timeout=5,
                              check=True, stdin=subprocess.DEVNULL, creationflags=NO_WINDOW).stdout.split()
        return said[0], datetime.fromisoformat(said[1])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):  # no git, or a copy without its history
        return None, None


def _only_here() -> None:
    if paths.PACKAGED:
        raise HTTPException(404, "Bản cài xem phiên bản ở /v1/app và /v1/updates.")


@router.get("", dependencies=[Depends(require_loopback_origin), Depends(_only_here)])
def source_copy() -> SourceCopy:
    versions, (commit, committed_at) = _versions(), _commit()
    return SourceCopy(version=versions.get("app"), corpus=versions.get("corpus"), commit=commit, committed_at=committed_at,
                      news=_news(versions.get("app")))


@router.post("/check", dependencies=[Depends(require_local_json), Depends(_only_here)])
def check() -> Published:
    import httpx

    versions = _versions()
    try:
        found = feed.fetch(versions["updates"]["url"], versions["updates"]["keys"]).app
    except feed.Untrusted as error:
        logger.error("source copy: the feed is refused: %s", error)
        raise HTTPException(502, "Thông tin về bản mới không có chữ ký hợp lệ nên app không dùng.") from None
    except (httpx.HTTPError, KeyError, TypeError):
        raise HTTPException(502, "Chưa kiểm tra được bản mới vì không kết nối được tới nơi tải.") from None
    if found is None:
        raise HTTPException(502, "Chưa có bản nào được phát hành.")
    return Published(version=found.version, newer=paths.version_key(found.version) > paths.version_key(versions.get("app")), notes=found.notes)

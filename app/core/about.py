"""What the pages need to know about this copy of the app: ``GET /v1/app``.

``address`` and ``mcp_address`` are where it really listens (app/core/address.py): a page open on
http://bk-agent.localhost cannot tell from its own address, and an agent outside the app is given these. ``packaged`` is
False for the app run from the repo, which has no version of its own (app/core/paths.py).

The packaged app opens on /welcome (a model, the search model, Google Calendar) until the student leaves that page with its
button; the file ``WELCOMED`` remembers it.
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import address, paths
from app.core.http_guard import require_local_json, require_loopback_origin
from app.core.updates import opening, service

router = APIRouter(prefix="/v1/app", tags=["app"])
WELCOMED = paths.HOME / "data" / "welcomed"


class About(BaseModel):
    packaged: bool
    version: str | None
    corpus: str | None
    update: str | None  # a new version that waits to be installed
    address: str
    mcp_address: str


@router.get("", dependencies=[Depends(require_loopback_origin)])
def about() -> About:
    """Every page asks when it opens (web/src/api/about.ts), which also shows that this version works."""
    opening.opened()
    return About(packaged=paths.PACKAGED, version=paths.APP_VERSION, corpus=paths.CORPUS_VERSION, update=service.waiting_version(),
                 address=address.app_url(), mcp_address=address.mcp_url())


def starts_on_welcome() -> bool:
    return paths.PACKAGED and not WELCOMED.exists()


@router.post("/welcomed", dependencies=[Depends(require_local_json)], status_code=204)
def leave_welcome() -> None:
    WELCOMED.parent.mkdir(parents=True, exist_ok=True)
    WELCOMED.touch()

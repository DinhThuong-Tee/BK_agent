"""What the pages need to know about this copy of the app: ``GET /v1/app``.

``address`` and ``mcp_address`` are where it really listens (app/core/address.py): a page open on
http://bk-agent.localhost cannot tell from its own address, and an agent outside the app is given these. ``packaged`` is
False for the app run from the repo, which has no version of its own (app/core/paths.py).
"""
from __future__ import annotations

from fastapi import APIRouter, Depends
from pydantic import BaseModel

from app.core import address, paths
from app.core.http_guard import require_loopback_origin

router = APIRouter(prefix="/v1/app", tags=["app"])


class About(BaseModel):
    packaged: bool
    version: str | None
    corpus: str | None
    address: str
    mcp_address: str


@router.get("", dependencies=[Depends(require_loopback_origin)])
def about() -> About:
    return About(packaged=paths.PACKAGED, version=paths.APP_VERSION, corpus=paths.CORPUS_VERSION,
                 address=address.app_url(), mcp_address=address.mcp_url())

from __future__ import annotations

from pathlib import Path

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import FileResponse, HTMLResponse, RedirectResponse, Response

from app.core import about
from app.core.paths import missing_part
from app.db.repositories import project_store
from app.skill_runtime.student_qa import search_model
from app.skill_runtime.student_qa.runtime_service import service
from app.schemas import HealthResponse

router = APIRouter()
# The web client (React + Vite + TypeScript in web/) is built with `npm run build` into app/web/dist; that build is
# the whole browser UI (the old HTML/JS pages were removed in Phase 6 step F7).
DIST_DIR = Path(__file__).resolve().parent / "web" / "dist"
NOT_BUILT = missing_part("phần giao diện", "Chạy `npm install` rồi `npm run build` trong thư mục web/, sau đó tải lại trang.")


def client_page(status_code: int = 200) -> Response:
    """index.html of the React client; its router picks the page from the address.

    A missing build is a Vietnamese HTML page, not raw JSON, since a person opened it in a browser (F081).
    """
    index = DIST_DIR / "index.html"
    if not index.is_file():
        return HTMLResponse(f'<!doctype html><html lang="vi"><meta charset="utf-8"><title>BK-Agent</title>'
                            f'<p>{NOT_BUILT}</p></html>', status_code=503, headers={"Cache-Control": "no-cache"})
    return FileResponse(index, status_code=status_code, headers={"Cache-Control": "no-cache"})


@router.get("/", include_in_schema=False)
def web_home() -> Response:
    if about.starts_on_welcome():
        return RedirectResponse("/welcome", status_code=307, headers={"Cache-Control": "no-store"})
    return client_page()


@router.get("/welcome", include_in_schema=False)
@router.get("/skills", include_in_schema=False)
@router.get("/mcp", include_in_schema=False)
@router.get("/connections", include_in_schema=False)
@router.get("/connections/google", include_in_schema=False)
@router.get("/projects", include_in_schema=False)
@router.get("/settings/files", include_in_schema=False)
@router.get("/settings/school", include_in_schema=False)
@router.get("/settings/models", include_in_schema=False)
@router.get("/settings/personal", include_in_schema=False)
@router.get("/settings/app", include_in_schema=False)
def web_client() -> Response:
    return client_page()


@router.get("/projects/{project_id}", include_in_schema=False)
def web_project_home(project_id: str) -> Response:
    try:
        project_store.require_project(project_id)
    except HTTPException as error:
        if error.status_code != 404:
            raise
        # An unknown project is a 404, shown by the client's own Vietnamese "not found" page, not raw JSON (F081).
        return client_page(404)
    return client_page()


@router.get("/assets/{path:path}", include_in_schema=False)
def web_assets(path: str) -> FileResponse:
    """Built JS/CSS; their names carry a content hash, so browsers may keep them for a year."""
    root = (DIST_DIR / "assets").resolve()
    target = (root / path).resolve()
    if not target.is_file() or root not in target.parents:
        raise HTTPException(404, "Không tìm thấy tệp.")
    return FileResponse(target, headers={"Cache-Control": "public, max-age=31536000, immutable"})


@router.get("/next", include_in_schema=False)
@router.get("/next/{path:path}", include_in_schema=False)
def web_next(request: Request, path: str = "") -> RedirectResponse:
    """The client lived under /next during the migration; old bookmarks land on the same page."""
    # "/next//evil.example" must not become the protocol-relative "//evil.example" (open redirect, F064).
    return RedirectResponse("/" + path.lstrip("/\\") + (f"?{request.url.query}" if request.url.query else ""), status_code=307)


@router.get("/planner", include_in_schema=False)
@router.get("/requests", include_in_schema=False)
def web_retired() -> RedirectResponse:
    return RedirectResponse("/", status_code=307)


@router.get("/health", response_model=HealthResponse, tags=["system"])
def health() -> HealthResponse:
    return HealthResponse(status="ok", documents=len(service.linear.passages), graphrag_ready=service.graph.ready,
                          search_model=search_model.state().phase == "ready")

"""GET /jobs/{id}: a long tool's job (``async_job``): pending, running, done or failed, with its result when ended."""
from __future__ import annotations

from fastapi import APIRouter, HTTPException, Request

router = APIRouter()


@router.get("/jobs/{job_id}")
def job(job_id: str, request: Request) -> dict:
    found = request.app.state.executor.jobs.get(job_id)
    if found is None:
        raise HTTPException(404, "Không có tác vụ này (hết hạn hoặc server đã khởi động lại).")
    return found.as_dict()

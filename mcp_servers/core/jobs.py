"""Long tools (``async_job: true`` in tool.yaml): the call answers at once with a ``job_id``; the work runs on the
executor's pool and its result is read at ``GET /jobs/{id}``.

Jobs live in memory only: a restart loses them (the caller is told the job is unknown). A finished job is kept for
``TTL_S``; at most ``MAX_JOBS`` are kept, the oldest finished go first.
"""
from __future__ import annotations

import threading
import time
import uuid
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Callable

TTL_S = 3600.0
MAX_JOBS = 200
PENDING, RUNNING, DONE, FAILED = "pending", "running", "done", "failed"


@dataclass
class Job:
    id: str
    tool: str
    status: str = PENDING
    created: float = field(default_factory=time.time)
    finished: float | None = None
    result: dict | None = None  # the same body the tool's HTTP route gives (ok + result, or ok=false + error)

    def as_dict(self) -> dict:
        data = {"job_id": self.id, "tool": self.tool, "status": self.status}
        if self.result is not None:
            data["result"] = self.result
        return data


class Jobs:
    def __init__(self, pool: Executor, ttl_s: float = TTL_S, max_jobs: int = MAX_JOBS):
        self._pool, self._ttl, self._max = pool, ttl_s, max_jobs
        self._jobs: dict[str, Job] = {}
        self._lock = threading.Lock()

    def submit(self, tool: str, work: Callable[[], tuple[bool, dict]]) -> Job:
        """``work`` returns (succeeded, body). It runs on the pool; its own errors are already mapped by the executor."""
        job = Job(uuid.uuid4().hex, tool)
        with self._lock:
            self._prune()
            self._jobs[job.id] = job

        def run() -> None:
            job.status = RUNNING
            try:
                succeeded, body = work()
            except BaseException:  # the executor maps every error; this is only a last guard
                succeeded, body = False, {"ok": False, "error": {"error_code": "INTERNAL", "message": "Tác vụ lỗi."}}
            job.result, job.finished = body, time.time()
            job.status = DONE if succeeded else FAILED

        self._pool.submit(run)
        return job

    def get(self, job_id: str) -> Job | None:
        with self._lock:
            return self._jobs.get(job_id)

    def _prune(self) -> None:
        now = time.time()
        for job_id, job in list(self._jobs.items()):
            if job.finished is not None and now - job.finished > self._ttl:
                del self._jobs[job_id]
        finished = sorted((job for job in self._jobs.values() if job.finished is not None), key=lambda job: job.finished)
        while len(self._jobs) >= self._max and finished:
            del self._jobs[finished.pop(0).id]

"""Upkeep that repeats while the app runs: one thread calls every job on each pass (app/main.py adds the jobs and starts
and stops the loop). The first pass is right at start; each job keeps its own schedule and skips a call that is too early.
"""
from __future__ import annotations

import logging
import threading

logger = logging.getLogger(__name__)
PASS_SECONDS = 15
jobs: list = []
_stop = threading.Event()
_worker: threading.Thread | None = None


def add(job) -> None:
    """Run ``job()`` on every pass; adding the same job again changes nothing."""
    if job not in jobs:
        jobs.append(job)


def run_jobs() -> None:
    """One pass; an error is logged and never stops the other jobs or the loop."""
    for job in list(jobs):
        try:
            job()
        except Exception:
            logger.exception("Background job %s failed", getattr(job, "__qualname__", job))


def start() -> None:
    global _worker
    if _worker and _worker.is_alive():
        return
    _stop.clear()

    def loop():
        while not _stop.is_set():
            run_jobs()
            _stop.wait(PASS_SECONDS)

    _worker = threading.Thread(target=loop, name="background-jobs", daemon=True)
    _worker.start()


def stop() -> None:
    _stop.set()
    if _worker:
        _worker.join(timeout=20)

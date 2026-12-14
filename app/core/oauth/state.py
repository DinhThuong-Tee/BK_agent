"""Pending OAuth authorisations (state -> PKCE verifier and context) for the local single-user app.

Google Calendar and the mail providers both start a browser OAuth flow, keep the state in a cookie and here,
and accept the callback once. Kept in memory on purpose: a restart simply means connecting again.
"""
from __future__ import annotations

import time

from fastapi import HTTPException


class PendingStates(dict):
    """``state -> (expires_at, *payload)``, bounded in size and age. Callers hold their own lock."""

    def __init__(self, ttl: float = 600, limit: int = 20):
        super().__init__()
        self.ttl, self.limit = ttl, limit

    def prune(self, now: float | None = None) -> list[str]:
        """Drop expired states; returns them so callers can drop related data."""
        now = time.monotonic() if now is None else now
        expired = [key for key, entry in self.items() if entry[0] <= now]
        for key in expired:
            self.pop(key, None)
        return expired

    def ensure_room(self, now: float | None = None) -> list[str]:
        """Prune, then refuse (429) when too many flows are still open. Returns the pruned states."""
        expired = self.prune(now)
        if len(self) >= self.limit:
            raise HTTPException(429, "Quá nhiều lượt kết nối. Thử lại sau 10 phút.")
        return expired

    def add(self, state: str, *payload, now: float | None = None) -> None:
        """Remember a new flow; refuses (429) when too many are still open."""
        now = time.monotonic() if now is None else now
        self.ensure_room(now)
        self[state] = (now + self.ttl, *payload)

    def take(self, state: str, now: float | None = None) -> tuple | None:
        """The payload of an open flow, removed so it is used once; None if unknown or expired."""
        entry = self.pop(state, None)
        now = time.monotonic() if now is None else now
        if not entry or entry[0] < now:
            return None
        return entry[1:]

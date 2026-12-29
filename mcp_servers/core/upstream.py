"""The client of ``runs: app`` tools back to the BK-Agent app on this computer (docs/mcp_server_plan.md).

Some tools cannot run in this process: the portal reads share the app's one Chrome window and its sign-in, and the
drafts, approvals and the 30-minute portal reading live in the app's memory. Their handlers call the app here.

- Every request has a timeout.
- Only an idempotent request (GET/HEAD, or one the handler marks so) is retried, twice, with backoff, and only on a
  connection error or a 5xx answer.
- After ``FAILURES`` failures in a row the breaker opens for ``OPEN_S`` seconds: calls fail at once with
  UPSTREAM_ERROR instead of piling up on an app that is down.
- An HTTP error becomes a ``ToolError`` with the app's own ``detail`` as the message.
- With ``app_key`` (Config.app_key) every request carries it in ``X-BK-Agent-Server``: the app opened from its window lets
  no other program in (app/core/entry.py). It says that this server asks, not that the app's own agent does.
- A call of an agent outside the app goes through ``OutsideClient``: only ``OUTSIDE_ROUTES``, the app's routes that serve
  no data of the student (DECISIONS.md D32).
"""
from __future__ import annotations

import threading
import time
from typing import Any, Callable

import httpx

from mcp_servers.core import owner_data
from mcp_servers.core.config import APP_PORT, HOST, PORT
from mcp_servers.core.errors import ErrorCode, ToolError

SERVER_HEADER = "X-BK-Agent-Server"  # app/core/entry.py SERVER_HEADER
FAILURES = 5
OPEN_S = 30.0
RETRIES = 2
BACKOFF_S = 0.2
APP_DOWN_HINT = f"App BK-Agent ({HOST}:{APP_PORT}) chưa chạy hoặc không phản hồi: mở app rồi gọi lại; không tự làm thay."
NOT_OURS = ("App BK-Agent chỉ nhận lời gọi từ server MCP do chính app mở.",
            f"Nối qua HTTP tới server của app (http://{HOST}:{PORT}/mcp/<server con>), đừng tự mở server riêng (--stdio).")
STATUS_CODES = {400: ErrorCode.INVALID_INPUT, 422: ErrorCode.INVALID_INPUT, 409: ErrorCode.INVALID_INPUT,
                401: ErrorCode.PERMISSION_DENIED, 403: ErrorCode.PERMISSION_DENIED, 404: ErrorCode.NOT_FOUND,
                408: ErrorCode.TIMEOUT, 504: ErrorCode.TIMEOUT}


# All an outside agent's call may ask the app for: the regulations corpus, the public request templates, and the school
# portals read in a new window where the agent's own user signs in (app/skill_runtime/academic_registration/guest_portal.py).
OUTSIDE_ROUTES = frozenset({("POST", "/retrieval"), ("GET", "/v1/sources/document"), ("GET", "/v1/student-requests"),
                            ("POST", "/v1/guest-portal/gpa"), ("POST", "/v1/guest-portal/marks"),
                            ("POST", "/v1/guest-portal/program"), ("POST", "/v1/guest-portal/timetable")})


class Breaker:
    def __init__(self, failures: int = FAILURES, open_s: float = OPEN_S, clock: Callable[[], float] = time.monotonic):
        self._limit, self._open_s, self._clock = failures, open_s, clock
        self._failures, self._opened = 0, None
        self._lock = threading.Lock()

    @property
    def state(self) -> str:
        with self._lock:
            if self._opened is None:
                return "closed"
            return "open" if self._clock() - self._opened < self._open_s else "half-open"

    def allow(self) -> bool:
        return self.state != "open"

    def success(self) -> None:
        with self._lock:
            self._failures, self._opened = 0, None

    def failure(self) -> None:
        with self._lock:
            self._failures += 1
            if self._failures >= self._limit:
                self._opened = self._clock()


def _detail(response: httpx.Response) -> str:
    try:
        data = response.json()
    except ValueError:
        return response.text[:500] or f"HTTP {response.status_code}"
    detail = data.get("detail") if isinstance(data, dict) else None
    return (detail if isinstance(detail, str) else str(detail or data))[:500]


class AppClient:
    def __init__(self, base_url: str, timeout_s: float, transport: httpx.BaseTransport | None = None,
                 breaker: Breaker | None = None, sleep: Callable[[float], None] = time.sleep, app_key: str | None = None):
        self._client = httpx.Client(base_url=base_url, timeout=timeout_s, transport=transport, follow_redirects=False,
                                    headers={SERVER_HEADER: app_key} if app_key else None)
        self.breaker = breaker or Breaker()
        self._sleep = sleep

    def close(self) -> None:
        self._client.close()

    def call(self, method: str, path: str, *, query: dict | None = None, body: dict | None = None,
             idempotent: bool | None = None, timeout_s: float | None = None, headers: dict | None = None) -> Any:
        """The app's JSON answer (or text). Raises ToolError on failure."""
        method = method.upper()
        idempotent = method in ("GET", "HEAD") if idempotent is None else idempotent
        attempts = 1 + (RETRIES if idempotent else 0)
        for attempt in range(attempts):
            if not self.breaker.allow():
                raise ToolError(ErrorCode.UPSTREAM_ERROR, "App BK-Agent vừa lỗi nhiều lần liền; tạm ngừng gọi 30 giây.",
                                APP_DOWN_HINT)
            last = attempt == attempts - 1
            try:
                response = self._client.request(method, path, params=query, json=body, headers=headers,
                                                **({"timeout": timeout_s} if timeout_s else {}))
            except httpx.TimeoutException:
                self.breaker.failure()
                if last:
                    raise ToolError(ErrorCode.TIMEOUT, "App BK-Agent không trả lời kịp.") from None
            except httpx.TransportError:
                self.breaker.failure()
                if last:
                    raise ToolError(ErrorCode.UPSTREAM_ERROR, "Không kết nối được app BK-Agent.", APP_DOWN_HINT) from None
            else:
                if response.status_code >= 500:
                    self.breaker.failure()
                    if last:
                        code = STATUS_CODES.get(response.status_code, ErrorCode.UPSTREAM_ERROR)
                        raise ToolError(code, f"App BK-Agent lỗi: {_detail(response)}")
                else:
                    self.breaker.success()
                    if response.status_code == 401:  # app/core/entry.py
                        raise ToolError(ErrorCode.PERMISSION_DENIED, *NOT_OURS)
                    if response.status_code >= 400:
                        code = STATUS_CODES.get(response.status_code, ErrorCode.UPSTREAM_ERROR)
                        raise ToolError(code, _detail(response))
                    if "json" in response.headers.get("content-type", ""):
                        return response.json()
                    return response.text
            self._sleep(BACKOFF_S * (3 ** attempt))
        raise AssertionError("unreachable")  # the last attempt always returns or raises


class OutsideClient:
    """The app as an outside agent's call may use it: ``OUTSIDE_ROUTES`` and nothing else."""

    def __init__(self, client: AppClient):
        self._client = client

    def call(self, method: str, path: str, **options: Any) -> Any:
        if (method.upper(), path) not in OUTSIDE_ROUTES:
            raise owner_data.Closed(f"{method.upper()} {path}")
        return self._client.call(method, path, **options)

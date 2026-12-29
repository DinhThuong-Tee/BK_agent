"""The client back to the app: retry only idempotent calls, map HTTP errors, open the breaker."""
from __future__ import annotations

import httpx
import pytest

from mcp_servers.core.errors import ErrorCode, ToolError
from mcp_servers.core.upstream import AppClient, Breaker


def client(handler, breaker=None) -> tuple[AppClient, list]:
    seen = []

    def record(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        return handler(request)

    return AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(record), breaker=breaker,
                     sleep=lambda seconds: None), seen


def test_json_answer() -> None:
    app, seen = client(lambda request: httpx.Response(200, json={"a": 1}))
    assert app.call("POST", "/v1/tools/x", body={"q": 1}) == {"a": 1}
    assert seen[0].method == "POST" and seen[0].content == b'{"q":1}'


def test_get_is_retried_on_5xx_and_connection_errors() -> None:
    answers = iter([httpx.Response(503), httpx.ConnectError("down"), httpx.Response(200, json={"ok": True})])

    def handler(request):
        answer = next(answers)
        if isinstance(answer, Exception):
            raise answer
        return answer

    app, seen = client(handler)
    assert app.call("GET", "/v1/x") == {"ok": True} and len(seen) == 3


def test_post_is_not_retried() -> None:
    app, seen = client(lambda request: httpx.Response(500, json={"detail": "hỏng"}))
    with pytest.raises(ToolError) as raised:
        app.call("POST", "/v1/drafts/x")
    assert raised.value.code is ErrorCode.UPSTREAM_ERROR and "hỏng" in raised.value.message and len(seen) == 1


@pytest.mark.parametrize("status, code", [(404, ErrorCode.NOT_FOUND), (422, ErrorCode.INVALID_INPUT),
                                          (409, ErrorCode.INVALID_INPUT), (403, ErrorCode.PERMISSION_DENIED),
                                          (418, ErrorCode.UPSTREAM_ERROR)])
def test_status_mapping(status, code) -> None:
    app, _ = client(lambda request: httpx.Response(status, json={"detail": "lý do của app"}))
    with pytest.raises(ToolError) as raised:
        app.call("GET", "/v1/x")
    assert raised.value.code is code and raised.value.message == "lý do của app"


def test_app_down_opens_the_breaker() -> None:
    def down(request):
        raise httpx.ConnectError("refused")

    now = [0.0]
    breaker = Breaker(failures=2, open_s=30, clock=lambda: now[0])
    app, seen = client(down, breaker)
    with pytest.raises(ToolError) as raised:
        app.call("POST", "/v1/x")
    assert "chưa chạy" in raised.value.hint
    with pytest.raises(ToolError):
        app.call("POST", "/v1/x")
    assert breaker.state == "open"
    with pytest.raises(ToolError, match="tạm ngừng"):
        app.call("POST", "/v1/x")
    assert len(seen) == 2
    now[0] = 31
    assert breaker.state == "half-open" and breaker.allow()


def test_timeout_is_timeout() -> None:
    def slow(request):
        raise httpx.ReadTimeout("slow")

    app, _ = client(slow)
    with pytest.raises(ToolError) as raised:
        app.call("POST", "/v1/x")
    assert raised.value.code is ErrorCode.TIMEOUT


def test_an_app_that_does_not_know_this_server_is_said_plainly():
    """A server another program started (stdio) has no key: the app opened from its window answers 401."""
    client = AppClient("http://127.0.0.1:8000", 5, transport=httpx.MockTransport(lambda request: httpx.Response(401, json={"detail": "x"})))
    with pytest.raises(ToolError) as refused:
        client.call("GET", "/v1/student-requests")
    assert refused.value.code == ErrorCode.PERMISSION_DENIED and "do chính app mở" in str(refused.value.message)
    assert "/mcp/" in refused.value.hint

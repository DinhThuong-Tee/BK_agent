"""MCP calls that wait for the student's word in the chat (docs/mcp_servers.md; owner, 2026-12-11).

A tool that asks first (agent/mcp_tools.py: a write tool of a server the student made, any tool of a server outside
the app) is never run when the model picks it. The run keeps the call in its own state (``work['call']``: tool,
arguments, a random nonce, ten minutes to answer) and ends at an ``mcp_call`` card; status ``awaiting_call``. The
card's «Cho phép một lần» or «Từ chối» sends a chat turn with ``ChatRequest.mcp_call`` {call_id, nonce, allow}; the
main path turns it into a continuation of the run (chat/main_path.py) and puts the answer in ``ANSWER`` for this turn.
The run takes the call out of its state before anything else (``take``), so a call runs at most once, and only with
the id and nonce of the card that showed it, before it expires. Any other message leaves it unrun: a typed "ok" or
"tiếp tục" is never an approval. There is no "always allow".
"""
from __future__ import annotations

import hmac
import secrets
from contextvars import ContextVar
from datetime import datetime, timedelta
from uuid import uuid4

ANSWER: ContextVar[dict | None] = ContextVar('mcp_call_answer', default=None)
TTL = timedelta(minutes=10)
DECLINED = 'Sinh viên đã từ chối lời gọi này nên nó không chạy. Không gọi lại; trả lời bằng dữ kiện đã có hoặc ask.'
UNANSWERED = 'Lời gọi này chưa được sinh viên duyệt nên không chạy.'
EXPIRED = 'Thẻ duyệt lời gọi này đã hết hạn nên nó không chạy.'


def ask(work: dict, tool: str, arguments: dict, target: dict, description: str, now: datetime) -> dict:
    """Keep the call in the run and return the ``mcp_call`` card (app/schemas.py McpCallAction). A connection to a
    server the agent found (agent/mcp_discovery.py ``target``) brings the found tool's own ``description`` and
    ``arguments`` to show, and ``connects``: the server's registry name, address and tools."""
    call = {'id': str(uuid4()), 'nonce': secrets.token_hex(32), 'tool': tool, 'arguments': arguments,
            'expires_at': (now + TTL).isoformat()}
    work['call'] = call
    if target.get('card'):  # a card of its own: the student's files to be moved or deleted (agent/file_tools.py)
        return {**target['card'], 'call_id': call['id'], 'nonce': call['nonce'], 'expires_at': call['expires_at']}
    card = {'type': 'mcp_call', 'call_id': call['id'], 'nonce': call['nonce'], 'server': target['server'],
            'server_title': target['server_title'], 'tool': target['tool'],
            'description': target.get('description', description)[:1200],
            'arguments': target.get('arguments', arguments), 'where': target['where'], 'expires_at': call['expires_at']}
    return {**card, 'connects': target['connects']} if target.get('connects') else card


def text(target: dict) -> str:
    if target.get('text'):
        return target['text']
    if target.get('connects'):
        return (f"Mình chưa có tool nào làm được việc này, nhưng tìm thấy MCP server «{target['server_title']}» "
                f"({target['where']}) trên MCP Registry. Đây là server của người lạ, app không kiểm chứng được. Chưa gửi gì: "
                f"bấm «Kết nối và cho phép một lần» để kết nối và gọi tool «{target['tool']}» với đúng tham số dưới đây, "
                "hoặc «Từ chối».")
    where = (f"MCP server ngoài app ({target['where']}); tham số dưới đây sẽ được gửi tới máy chủ đó" if target['where']
             else 'API của app trên máy này')
    return (f"Để làm tiếp, mình cần gọi tool «{target['tool']}» của server «{target['server_title']}» ({where}). "
            "Chưa gửi gì: bấm «Cho phép một lần» để gọi đúng lời gọi này, hoặc «Từ chối».")


def take(work: dict, now: datetime) -> tuple[dict | None, str | None]:
    """(the call the run kept, what to do with it): 'allow', or the reason it does not run; (None, None) without one.
    The call leaves the run's state here, whatever the answer."""
    call = work.pop('call', None)
    if call is None:
        return None, None
    answer = ANSWER.get()
    if not answer or str(answer.get('call_id')) != call['id'] or not hmac.compare_digest(str(answer.get('nonce')), call['nonce']):
        return call, UNANSWERED
    if now >= datetime.fromisoformat(call['expires_at']):
        return call, EXPIRED
    return call, 'allow' if answer.get('allow') else DECLINED

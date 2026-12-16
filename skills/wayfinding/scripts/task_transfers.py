"""Mixin của TaskAgent (hook ``turn_notices``): khi lịch học đã lưu trên máy đổi trong cuộc trò chuyện (ghi nhận TKB,
đưa lớp vào lịch, sửa hay xóa lớp), báo một lần dưới câu trả lời các cặp buổi liền nhau không kịp đi bộ
(``transfers.find``).

Lượt đầu của mỗi phiên chỉ ghi dấu của lịch (``transfers.signature``), không báo: mở chat mới không lặp lại cảnh báo
cũ; muốn xem lại thì nhắn «chỉ đường giữa các lớp». Một cặp đã báo trong phiên không báo lại.
"""
from __future__ import annotations

from mcp_servers.services.wayfinding import next_class, transfers

SEEN = "class_transfers_signature"
TOLD = "class_transfers_told"
MAX_TOLD = 200


class TransferNoticesMixin:
    def turn_notices(self, state):
        events = next_class._events()
        mark = transfers.signature(events)
        before = state.get(SEEN)
        state[SEEN] = mark
        if before is None or before == mark:
            return []
        found, _ = transfers.find(events)
        told = list(state.get(TOLD) or [])
        fresh = [item for item in found if item.key not in told]
        if not fresh:
            return []
        state[TOLD] = (told + [item.key for item in fresh])[-MAX_TOLD:]
        return [transfers.notice(fresh)]

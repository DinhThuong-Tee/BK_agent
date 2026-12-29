"""/tiendo on the portal: the school's per-term summary read from QLĐT in the app's Chrome window (``portal.py``);
when the portal cannot be read, why, then the estimate from the saved grades
(mcp_servers/services/academic_progress/progress.py ``answer``). Served to the MCP server as ``get_gpa`` through the
app's /v1/tools route (agent_tools.py). Split from progress.py on 2026-12-16 (docs/mcp_server_plan.md, bước 4c): the
estimate moved to the MCP server, the portal read stays in the app, which owns the Chrome window.
"""
from __future__ import annotations

import contextvars
from pathlib import Path

from app.core import progress as steps
from app.skill_runtime.academic_progress import portal
from app.skill_runtime.academic_registration.qldt_portal import SIGN_IN_WAIT, portal as qldt
from mcp_servers.services.academic_progress import progress

PORTAL_NOTES = {
    "authentication_required": f"Mình đã mở cổng QLĐT trong cửa sổ trình duyệt và chờ {SIGN_IN_WAIT // 60} phút nhưng chưa "
                               "thấy bạn đăng nhập. Bạn đăng nhập trong cửa sổ đó (không gửi mật khẩu vào chat) rồi nhắn "
                               "lại để xem số liệu của Trường.",
    "busy": "Cổng QLĐT đang làm một việc khác trong cửa sổ trình duyệt, nên mình chưa đọc được số liệu của Trường. "
            "Bạn thử lại sau ít phút.",
    "timeout": "Cổng QLĐT không phản hồi, nên mình chưa đọc được số liệu của Trường.",
    "empty": "Cổng QLĐT chưa có học kỳ nào trong bảng điểm tổng hợp của bạn.",
    "data": "Cổng QLĐT trả dữ liệu không đúng dạng bảng điểm tổng hợp, nên mình không dùng.",
}
PORTAL_UNREADABLE = "Mình chưa đọc được bảng điểm tổng hợp trên cổng QLĐT lúc này."


def _stop_pressed() -> bool:
    try:
        steps.checkpoint()
    except steps.Stopped:
        return True
    return False


def command_answer(rules_folder: Path | None = None) -> tuple[str, str]:
    """(text, status) of /tiendo: the portal's numbers; otherwise why not, then the estimate from saved grades."""
    steps.report("Đọc bảng điểm tổng hợp trên cổng QLĐT")
    result = qldt.run("aggregate_result")
    if result.get("status") == "authentication_required":
        # Wait in the window for the sign-in and go on by itself; Dừng is checked from the portal's thread.
        steps.report("Chờ bạn đăng nhập QLĐT trong cửa sổ trình duyệt")
        turn = contextvars.copy_context()
        result = qldt.run("aggregate_result", SIGN_IN_WAIT, lambda: turn.run(_stop_pressed))
        if result.get("status") == "stopped":
            steps.checkpoint()  # raises Stopped: nothing was read or written
        else:
            steps.report("Đọc bảng điểm tổng hợp trên cổng QLĐT")
    status = result.get("status")
    if status == "finished":
        try:
            terms = portal.parse(result.get("body") or "")
        except portal.PortalData:
            status = "data"
        else:
            if terms:
                steps.detail(f"{len(terms)} học kỳ")
                return portal.render(terms) + "\n\nĐiểm từng môn, gồm cả các lần học lại: nhắn «xem điểm từng môn».", "done"
            status = "empty"
    note = PORTAL_NOTES.get(status, PORTAL_UNREADABLE)
    text, local_status = progress.answer(rules_folder)
    return note + "\n\nDưới đây là phần tính từ điểm bạn đã lưu trong hồ sơ học tập.\n\n" + text, local_status

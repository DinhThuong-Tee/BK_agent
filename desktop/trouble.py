"""The window when the app server does not start: try again, go back to the version before when its installer is still here
(app/core/updates/opening.py), or save the diagnostic file (app/core/diagnostics.py). The page has only what the window gives
it, since no server answers.
"""
from __future__ import annotations

import html
import logging
from pathlib import Path
from typing import Callable

log = logging.getLogger(__name__)

STYLE = """
:root{--bg:#f4f6fa;--ink:#0f172a;--muted:#475569;--line:#cbd5e1;--card:#fff;--blue:#1d4ed8}
@media(prefers-color-scheme:dark){:root{--bg:#0b1120;--ink:#f1f5f9;--muted:#a8b3c7;--line:#334155;--card:#151e33;--blue:#2f5fe0}}
body{margin:0;min-height:100vh;display:grid;place-items:center;background:var(--bg);color:var(--ink);font:14px/1.6 'Segoe UI',system-ui,sans-serif}
main{max-width:520px;padding:24px}
h1{margin:0 0 8px;font-size:22px;line-height:1.3}
p{margin:0 0 20px;color:var(--muted)}
div{display:flex;flex-wrap:wrap;gap:8px}
button{padding:8px 14px;border:1px solid var(--line);border-radius:9px;background:var(--card);color:var(--ink);font:600 13.5px/1.4 inherit;cursor:pointer}
button.first{border-color:var(--blue);background:var(--blue);color:#fff}
button:focus-visible{outline:2px solid var(--blue);outline-offset:2px}
button:disabled{opacity:.6;cursor:default}
#said{margin:16px 0 0;overflow-wrap:anywhere}
"""
SCRIPT = """
const said = document.getElementById("said"), buttons = [...document.querySelectorAll("button")];
buttons.forEach(button => button.addEventListener("click", async () => {
  buttons.forEach(one => { one.disabled = true; });
  said.textContent = "";
  try { said.textContent = await window.pywebview.api.after_failure(button.id); }
  catch { said.textContent = "Chưa làm được. Hãy đóng cửa sổ này rồi mở lại BK-Agent."; }
  buttons.forEach(one => { one.disabled = false; });
}));
"""


def page(before: str | None) -> str:
    """``before``: the version to go back to, None when there is none."""
    back = f"<button id='back'>Quay lại bản {html.escape(before)}</button>" if before else ""
    return (f"<!doctype html><html lang='vi'><head><meta charset='utf-8'><title>BK-Agent</title><style>{STYLE}</style></head><body><main>"
            "<h1>BK-Agent chưa khởi động được</h1>"
            "<p>Dữ liệu của bạn vẫn còn nguyên. Thử lại thường là đủ; nếu vẫn hỏng, lưu gói chẩn đoán rồi gửi cho người hỗ trợ.</p>"
            f"<div><button id='again' class='first'>Thử lại</button>{back}<button id='report'>Lưu gói chẩn đoán</button></div>"
            f"<p id='said' role='status'></p></main><script>{SCRIPT}</script></body></html>")


class AfterFailure:
    """What the three buttons do; each answers with the line to show under them."""

    def __init__(self, *, again: Callable[[], None], back: Callable[[], bool], close: Callable[[], None],
                 ask_save_path: Callable[[str], str | None]):
        self.again, self.back, self.close, self.ask_save_path = again, back, close, ask_save_path

    def __call__(self, button: object) -> str:
        if button == "again":
            self.again()
            return "Đang mở lại…"
        if button == "back":
            if not self.back():
                return "Chưa chạy được bộ cài của bản trước. Windows hoặc phần mềm diệt virus có thể đang chặn nó."
            self.close()
            return "Đang quay lại bản trước…"
        return self._save() if button == "report" else ""

    def _save(self) -> str:
        from app.core import diagnostics

        path = self.ask_save_path(diagnostics.file_name())
        if not path:
            return ""
        try:
            Path(path).write_text(diagnostics.report(), encoding="utf-8-sig", newline="\r\n")
        except Exception:  # noqa: BLE001 - the app is broken already; say so and go on
            log.exception("Desktop: could not save the diagnostic file")
            return "Chưa lưu được gói chẩn đoán. Hãy gửi tệp nhật ký app.log trong thư mục logs của BK-Agent."
        return f"Đã lưu: {path}"

"""The real path behind the one the model wrote (docs/computer_files.md «Tên bị che»).

The model sees file names with the student's personal data masked (app/core/pii.py): «BT1 [tên đã che].docx». A path it
gives back is looked up on the disk, folder by folder: the only name there that is masked like that is the one it stands
for. With none, or more than one, the path is refused; text that is masked is never written into a file."""
from __future__ import annotations

import os
import re

from app.core.pii import redact_user_text
from mcp_servers.services.computer_files import inside, secrets_kept

MASKED = re.compile(r"\[[^\[\]\n]{0,40}đã che[^\[\]\n]{0,40}\]|\[BK-Agent đã chặn")
HIDDEN_NAME = ("«{path}» có phần tên app đã che trước khi gửi cho model, và app không tìm được đúng một tệp hay thư mục như vậy. Chép nguyên "
               "đường dẫn cũ; đặt tên mới thì không dùng phần đã che, hoặc báo sinh viên tự làm.")
HIDDEN_TEXT = ("Đoạn cần ghi có thông tin app đã che trước khi gửi cho model, nên app không sửa chỗ đó. Báo sinh viên tự sửa đoạn này, "
               "hoặc chọn đoạn khác không có phần đã che.")


def real_path(path: str, known: dict[str, str] | None = None) -> str:
    """``path`` with the real name wherever the model was given a masked one: from ``known`` (filled here), else from the
    disk. ``inside.Refused`` when there is none, or more than one."""
    if not MASKED.search(path):
        return path
    known = {} if known is None else known
    drive, parts = inside.split(path)
    found: list[str] = []
    for name in parts:
        if MASKED.search(name):
            if name not in known:
                folder = inside.locate(inside.joined(drive, found), folder=True)  # refuses a link or a closed place before its names are looked at
                try:
                    alike = [entry for entry in os.listdir(folder.path) if redact_user_text(entry) == name]
                except OSError:
                    alike = []
                if len(alike) != 1:
                    raise inside.Refused(HIDDEN_NAME.format(path=path))
                known[name] = alike[0]
            name = known[name]
        found.append(name)
    return inside.joined(drive, found)


def refusal(text: str) -> str | None:
    """Why this text may not be written into a file, or None."""
    if MASKED.search(text):
        return HIDDEN_TEXT
    if secrets_kept.text(text):
        return "Đoạn cần ghi có khóa bí mật nên app không ghi."
    return None

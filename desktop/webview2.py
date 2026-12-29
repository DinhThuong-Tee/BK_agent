"""Microsoft Edge WebView2, which draws the app's window. Windows 11 has it, some Windows 10 computers do not. The installer
adds it when there is a network, so the app looks once more each time it opens."""
from __future__ import annotations

import subprocess
import sys
from typing import Callable

from app.core.paths import PROGRAM

INSTALLER = PROGRAM / "webview2" / "MicrosoftEdgeWebview2Setup.exe"  # Microsoft's own small one; only in the packaged app
PAGE = "https://developer.microsoft.com/microsoft-edge/webview2/"
CLIENT = r"Microsoft\EdgeUpdate\Clients\{F3017226-FE2A-4295-8BDF-00C3A9A7E4C5}"
MISSING = "Máy này chưa có Microsoft Edge WebView2, phần Windows dùng để hiện cửa sổ của BK-Agent.\n\n"


def found() -> bool:
    """Installed for the computer or for this user, where the window library looks too (webview/platforms/winforms.py)."""
    if sys.platform != "win32":
        return True
    import winreg

    for root, key in ((winreg.HKEY_LOCAL_MACHINE, rf"SOFTWARE\WOW6432Node\{CLIENT}"), (winreg.HKEY_CURRENT_USER, rf"SOFTWARE\{CLIENT}")):
        try:
            with winreg.OpenKey(root, key) as handle:
                if winreg.QueryValueEx(handle, "pv")[0] not in ("", "0.0.0.0"):
                    return True
        except OSError:
            continue
    return False


def ready(tell: Callable[[str], None], ask: Callable[[str], bool]) -> bool:
    """There is a WebView2, or the user let Microsoft's installer add it now; ``tell`` and ``ask`` are message boxes."""
    if found():
        return True
    if not INSTALLER.is_file():
        tell(f"{MISSING}Tải ở {PAGE}, cài xong rồi mở lại BK-Agent.")
        return False
    if not ask(f"{MISSING}Bấm OK để tải và cài từ Microsoft: cần mạng, không cần quyền quản trị, mất vài phút. "
               "Cài xong BK-Agent tự mở."):
        return False
    subprocess.run([str(INSTALLER), "/install"], check=False)  # shows its own progress
    if found():
        return True
    tell("Chưa cài được Microsoft Edge WebView2. Kiểm tra mạng rồi mở lại BK-Agent.")
    return False

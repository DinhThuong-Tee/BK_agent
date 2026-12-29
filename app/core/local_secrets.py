"""Small local secret files: Windows DPAPI for the current OS user, private file mode elsewhere.

The one place secrets are encrypted: Google Calendar and the mail providers store their tokens here.
Values never leave this module in plain text except to the caller that asked for them.
"""
from __future__ import annotations

import ctypes
import json
import os
import tempfile
from pathlib import Path

from app.core.files import put_in_place


def protect(data: bytes, decrypt: bool = False) -> bytes:
    if os.name != "nt":
        return data
    from ctypes import wintypes

    class Blob(ctypes.Structure):
        _fields_ = [("size", wintypes.DWORD), ("data", ctypes.POINTER(ctypes.c_ubyte))]

    buffer = ctypes.create_string_buffer(data)
    source = Blob(len(data), ctypes.cast(buffer, ctypes.POINTER(ctypes.c_ubyte)))
    target = Blob()
    crypt32 = ctypes.WinDLL("crypt32", use_last_error=True)
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    function = crypt32.CryptUnprotectData if decrypt else crypt32.CryptProtectData
    function.argtypes = [ctypes.POINTER(Blob), ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p, ctypes.c_void_p,
                         wintypes.DWORD, ctypes.POINTER(Blob)]
    function.restype = wintypes.BOOL
    kernel32.LocalFree.argtypes = [ctypes.c_void_p]
    kernel32.LocalFree.restype = ctypes.c_void_p
    if not function(ctypes.byref(source), None, None, None, None, 1, ctypes.byref(target)):
        raise OSError("Không thể bảo vệ/đọc dữ liệu bí mật của người dùng Windows hiện tại.")
    try:
        return ctypes.string_at(target.data, target.size)
    finally:
        kernel32.LocalFree(target.data)


def save(path: Path, value: dict) -> None:
    """Encrypt and atomically replace `path`."""
    path.parent.mkdir(parents=True, exist_ok=True)
    encrypted = protect(json.dumps(value).encode("utf-8"))
    temporary = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as output:
            temporary = Path(output.name)
            os.chmod(temporary, 0o600)
            output.write(encrypted)
        put_in_place(temporary, path)
    finally:
        if temporary:
            temporary.unlink(missing_ok=True)


def load(path: Path) -> dict | None:
    """The decrypted value, or None when the file is missing or unreadable for this OS user."""
    try:
        return json.loads(protect(path.read_bytes(), decrypt=True))
    except (OSError, ValueError):
        return None

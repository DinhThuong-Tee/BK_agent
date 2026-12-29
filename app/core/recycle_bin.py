"""Send a file to the Windows Recycle Bin, so what the agent deletes can be found again the way the user knows."""
from __future__ import annotations

import ctypes
import os
import sys
from ctypes import wintypes

_DELETE = 3
_ALLOW_UNDO, _NO_CONFIRMATION, _SILENT, _NO_ERROR_UI, _WANT_NUKE_WARNING = 0x40, 0x10, 0x4, 0x400, 0x4000


class _Operation(ctypes.Structure):
    if sys.platform == "win32" and ctypes.sizeof(ctypes.c_void_p) == 4:
        _pack_ = 1
    _fields_ = [("hwnd", ctypes.c_void_p), ("func", ctypes.c_uint), ("source", ctypes.c_wchar_p),
                ("target", ctypes.c_wchar_p), ("flags", ctypes.c_ushort), ("aborted", wintypes.BOOL),
                ("names", ctypes.c_void_p), ("title", ctypes.c_wchar_p)]


def recycle(path: str) -> bool:
    """True when the file is now in the Recycle Bin. False, with the file still there, when Windows cannot do that: a path
    longer than its shell takes, a drive without a bin."""
    plain = path[4:] if path.startswith("\\\\?\\") else path
    if sys.platform != "win32" or len(plain) >= 260:
        return False
    operation = _Operation(func=_DELETE, source=plain + "\0",  # a list of names, ended by an empty one
                           flags=_ALLOW_UNDO | _NO_CONFIRMATION | _SILENT | _NO_ERROR_UI | _WANT_NUKE_WARNING)
    failed = ctypes.windll.shell32.SHFileOperationW(ctypes.byref(operation))
    return not failed and not operation.aborted and not os.path.lexists(path)

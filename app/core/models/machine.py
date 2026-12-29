"""Can this computer run a model of its own fast enough to chat with (docs/model_settings.md, «Máy nào chạy được Ollama»).

Asked before «Tải về Ollama» takes 6 GB of the student's disk. What decides it is reading: a decision sends about 15,000
tokens, and measured on an i7-1270P with 16 GB and no graphics card (2026-12-29) a 7B model reads 35 of them a second, about
7 minutes before the first word. A card with memory of its own reads them in seconds.
"""
from __future__ import annotations

import ctypes
import functools
import sys
from dataclasses import dataclass

GIB = 1024**3
# A 7B model (4.7 GB) with the context of a decision (ollama.CONTEXT_TOKENS, 1.4 GB) and room for the screen.
GOOD_CARD = 7.5
SMALL_CARD = 5.5  # most of the model fits, the rest runs on the processor
DISPLAY_ADAPTERS = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"


@dataclass(frozen=True)
class Machine:
    ram: float  # GB
    card: str | None  # the graphics card with the most memory of its own; a processor's built-in graphics has none
    card_memory: float  # GB


def _ram() -> float:
    class Status(ctypes.Structure):
        _fields_ = [("length", ctypes.c_ulong), ("load", ctypes.c_ulong), *((name, ctypes.c_ulonglong) for name in (
            "total", "free", "total_page", "free_page", "total_virtual", "free_virtual", "free_extended"))]

    status = Status(length=ctypes.sizeof(Status))
    ctypes.windll.kernel32.GlobalMemoryStatusEx(ctypes.byref(status))
    return status.total / GIB


def _cards() -> list[tuple[str, float]]:
    """(name, GB) of every card whose driver tells Windows how much memory the card has (NVIDIA and AMD do)."""
    import winreg

    found = []
    with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, DISPLAY_ADAPTERS) as adapters:
        for index in range(winreg.QueryInfoKey(adapters)[0]):
            try:
                with winreg.OpenKey(adapters, winreg.EnumKey(adapters, index)) as adapter:
                    size = winreg.QueryValueEx(adapter, "HardwareInformation.qwMemorySize")[0]
                    found.append((str(winreg.QueryValueEx(adapter, "DriverDesc")[0]), int(size) / GIB))
            except (OSError, ValueError, TypeError):
                continue  # "Properties" is closed to a normal user; another adapter does not say
    return found


@functools.cache
def look() -> Machine | None:
    """None: not Windows, or it does not say."""
    if sys.platform != "win32":
        return None
    try:
        card, memory = max(_cards(), key=lambda item: item[1], default=(None, 0.0))
        return Machine(_ram(), card, memory)
    except OSError:
        return None


def advice(machine: Machine | None) -> dict:
    """``level`` good, slow or no, and why, for the page beside «Tải về Ollama»."""
    if machine is None:
        return {"level": "slow", "why": "BK-Agent chưa xem được cấu hình máy này. Ollama cần card đồ họa rời từ 8 GB để trả lời nhanh."}
    here = f"Máy này có RAM {machine.ram:.0f} GB" + (f" và card {machine.card} {machine.card_memory:.0f} GB" if machine.card else ", không có card đồ họa rời")
    if machine.card_memory >= GOOD_CARD:
        return {"level": "good", "why": f"{here}: đủ sức chạy model ngay trên máy."}
    if machine.card_memory >= SMALL_CARD:
        return {"level": "slow", "why": f"{here}: chạy được nhưng chậm, vì model không nằm gọn trong bộ nhớ của card."}
    return {"level": "no", "why": f"{here}, nên mỗi câu trả lời có thể mất trên 5 phút. Bạn nên dùng một model có key."}

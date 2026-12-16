"""Tòa, mốc và mã phòng cho skill Chỉ đường.

Dữ liệu ở `config/wayfinding/places.yaml` (dựng từ OSM bằng scripts/wayfinding_build.py, chủ dự án duyệt) và hình khối
tòa ở `config/wayfinding/basemap.json`. Chỉ đọc; không gọi mạng.
"""
from __future__ import annotations

import json
import math
import re
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

import yaml

from app.core.routing_text import fold

DATA = Path(__file__).resolve().parents[3] / "config" / "wayfinding"

LAT0 = 21.0045
M_LAT = 111_320.0
M_LON = 111_320.0 * math.cos(math.radians(LAT0))


def dist_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot((a[0] - b[0]) * M_LAT, (a[1] - b[1]) * M_LON)


@dataclass(frozen=True, slots=True)
class Place:
    osm: str
    name: str
    code: str | None
    aliases: tuple[str, ...]
    kind: str
    campus: bool
    levels: int | None
    point: tuple[float, float]
    entrances: tuple[tuple[float, float], ...]
    units: tuple[str, ...]
    outline: tuple[tuple[float, float], ...]

    @property
    def label(self) -> str:
        """Tên để nói với sinh viên: «tòa D3-5», «Thư viện Tạ Quang Bửu», «Cổng Parabol»."""
        if self.kind == "building" and self.code and re.fullmatch(r"(?:Nhà |Tòa |Toà )?" + re.escape(self.code), self.name, re.I):
            return f"tòa {self.code}"
        return self.name


@dataclass(frozen=True, slots=True)
class Destination:
    place: Place
    room: str | None = None
    floor: int | None = None


@lru_cache(maxsize=1)
def load() -> tuple[Place, ...]:
    raw = yaml.safe_load((DATA / "places.yaml").read_text(encoding="utf-8"))["places"]
    outlines = {b["id"]: b["poly"] for b in json.loads((DATA / "basemap.json").read_text(encoding="utf-8"))["buildings"]}
    places = []
    for item in raw:
        if item.get("hidden"):
            continue
        places.append(Place(
            osm=str(item["osm"]), name=str(item["name"]), code=item.get("code"),
            aliases=tuple(str(a) for a in item.get("aliases") or ()), kind=str(item["kind"]),
            campus=bool(item.get("campus")), levels=item.get("levels"),
            point=(float(item["lat"]), float(item["lon"])),
            entrances=tuple((float(e["lat"]), float(e["lon"])) for e in item.get("entrances") or ()),
            units=tuple(str(u) for u in item.get("units") or ()),
            outline=tuple((float(a), float(b)) for a, b in outlines.get(str(item["osm"]), ()))))
    return tuple(places)


def _code_key(code: str) -> str:
    return re.sub(r"[\s.\-]", "", code.upper())


@lru_cache(maxsize=1)
def _codes() -> tuple[dict[str, Place], re.Pattern]:
    """Mã tòa → tòa (ưu tiên tòa của trường) và một regex bắt mọi cách viết mã («D3-5», «D35», «D3.5», «d3 5»)."""
    by_key: dict[str, Place] = {}
    for place in sorted(load(), key=lambda p: not p.campus):
        if place.kind == "building" and place.code and len(place.code) >= 2:
            by_key.setdefault(_code_key(place.code), place)
    variants = []
    for place in by_key.values():
        parts = re.findall(r"[A-Za-z]+|\d+", place.code)
        variants.append(r"[\s.\-]?".join(re.escape(p) for p in parts))
    variants.sort(key=len, reverse=True)
    pattern = re.compile(r"(?<![A-Za-z0-9])(" + "|".join(variants) + r")(?![A-Za-z0-9])", re.I)
    return by_key, pattern


ROOM_AFTER = re.compile(r"^\s*(?:[-.]\s*|\s+)?(?:(?:phòng|phong|p\.?)\s*)?(\d{3,4}[A-Za-z]?)(?![\w])", re.I)
ROOM_WORD = re.compile(r"(?<![\w])(?:phòng|phong|p\.)\s*(\d{3,4}[A-Za-z]?)(?![\w])", re.I)


def floor_of(room: str) -> int | None:
    """Tầng theo số phòng: 301 → 3, 1004 → 10 (tầng 1 là tầng trệt)."""
    digits = re.match(r"\d+", room)
    if not digits or len(digits[0]) < 3:
        return None
    floor = int(digits[0]) // 100
    return floor or None


def parse_room(text: str) -> Destination | None:
    """Tòa và phòng trong «D3-5-301», «D35 301», «TC-208», «phòng 301 nhà D3-5», «C7»."""
    by_key, pattern = _codes()
    for match in pattern.finditer(text):
        place = by_key.get(_code_key(match[1]))
        if not place:
            continue
        after = ROOM_AFTER.match(text[match.end():])
        room = after[1] if after else None
        if not room:
            word = ROOM_WORD.search(text)
            room = word[1] if word else None
        if room:
            room = room.upper()
        return Destination(place, room, floor_of(room) if room else None)
    return None


def _words(text: str) -> str:
    return " " + re.sub(r"[^a-z0-9]+", " ", fold(text)).strip() + " "


def find_place(text: str) -> tuple[Place, int] | None:
    """Mốc mà câu nhắc tới theo tên, tên khác hay đơn vị đặt trong tòa (Ban Đào tạo → C1), kèm độ dài chữ khớp.
    Tên dài khớp trước; bằng nhau thì ưu tiên mốc của trường rồi đến tòa nhà."""
    folded = _words(text)
    best: tuple[tuple, Place] | None = None
    for place in load():
        for label in (place.name, *place.aliases, *place.units):
            key = _words(label)
            if len(key.strip()) < 3 or key not in folded:
                continue
            score = (len(key.strip()), place.campus, place.kind == "building")
            if best is None or score > best[0]:
                best = (score, place)
    return (best[1], best[0][0]) if best else None


def find(text: str) -> Destination | None:
    """Đích hoặc điểm đi trong một đoạn chữ. Mã tòa («D3-5 301») và tên mốc («Nhà ăn A1-5», «cổng Parabol») cùng được
    thử; cái khớp đoạn chữ dài hơn thắng, bằng nhau thì lấy mã tòa (có thêm số phòng)."""
    if not text.strip():
        return None
    room = parse_room(text)
    named = find_place(text)
    if named and (not room or (named[0] != room.place and named[1] > len(_words(room.place.code or "").strip()))):
        return Destination(named[0])
    return room


def gates() -> tuple[Place, ...]:
    return tuple(p for p in load() if p.kind == "gate")


def nearest_gate(point: tuple[float, float]) -> tuple[Place, float] | None:
    found = [(g, dist_m(point, g.point)) for g in gates()]
    return min(found, key=lambda item: item[1]) if found else None


@lru_cache(maxsize=1)
def ward_rings() -> tuple[tuple[tuple[float, float], ...], ...]:
    """Ranh giới phường Bách Khoa cũ (config/wayfinding/ward.json), mỗi vòng là một dãy (lat, lon) khép kín."""
    payload = json.loads((DATA / "ward.json").read_text(encoding="utf-8"))
    return tuple(tuple((float(a), float(b)) for a, b in ring) for ring in payload["rings"])

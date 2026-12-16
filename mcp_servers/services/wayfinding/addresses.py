"""Số nhà → tọa độ cho điểm đi của /chiduong (bước W3 của docs/wayfinding_plan.md).

Làm hoàn toàn trên máy, không gửi địa chỉ ra ngoài (quyết định 3). Thứ tự thử:

1. số nhà có trong OSM (`config/wayfinding/addresses.json`);
2. nội suy giữa hai số gần nhất cùng phố (hoặc cùng ngõ), cùng chẵn/lẻ, cách nhau không quá ``MAX_GAP`` số;
3. chỉ có một số gần (cùng chẵn/lẻ, lệch không quá ``NEAR_GAP``): lấy số đó, nói rõ là ước lượng;
4. số trong một ngõ mà ngõ không có số nhà nào: lấy đầu ngõ (chỗ ngõ gặp phố), vì đi ra phố nào cũng qua đó;
5. còn lại: hỏi sinh viên một mốc gần đó.

Cách viết «40/12 Tạ Quang Bửu» hiểu theo kiểu Hà Nội: nhà số 12 trong ngõ 40.
"""
from __future__ import annotations

import json
import re
from collections import Counter
from dataclasses import dataclass
from functools import lru_cache

from app.core.routing_text import fold
from mcp_servers.services.wayfinding import graph as graph_mod
from mcp_servers.services.wayfinding.places import DATA, dist_m

MAX_GAP = 40    # hai số bao quanh cách nhau quá xa thì nội suy không còn đáng tin
NEAR_GAP = 8    # chỉ có một phía: lấy số gần nếu lệch không quá chừng này
PREFIX = re.compile(r"^(?:pho|duong|dg|p)\s+")
LANE = re.compile(r"^(ngo|ngach|hem)\s+(\d+[a-z]?(?:/\d+[a-z]?)*)\s+(.+)$")


@dataclass(frozen=True, slots=True)
class Address:
    """Một địa chỉ đã đọc được từ câu: số nhà, ngõ (nếu có), phố (khóa đã gấp dấu)."""
    number: str
    lane: str | None
    street: str          # khóa phố, ví dụ "ta quang buu"
    street_name: str     # tên để nói lại, ví dụ "Tạ Quang Bửu"

    @property
    def label(self) -> str:
        lane = f" ngõ {self.lane}" if self.lane else ""
        return f"số {self.number}{lane} {self.street_name}"


@dataclass(frozen=True, slots=True)
class Located:
    point: tuple[float, float]
    note: str = ""       # rỗng: đúng số nhà có trong OSM; khác rỗng: cách ước lượng, nói cho sinh viên biết


def _key(name: str) -> str:
    text = re.sub(r"[^a-z0-9/ ]+", " ", fold(name))
    text = re.sub(r"\s+", " ", text).strip()
    return PREFIX.sub("", text)


def _split_lane(key: str) -> tuple[str | None, str]:
    """«ngo 40 pho ta quang buu» → ("40", "ta quang buu"); phố thường → (None, key)."""
    found = LANE.match(key)
    if not found or found[1] != "ngo":
        return None, key
    return found[2], PREFIX.sub("", found[3])


def _number(text: str) -> int | None:
    found = re.match(r"\d+", text)
    return int(found[0]) if found else None


@lru_cache(maxsize=1)
def _data() -> tuple[dict[str, str], dict[tuple[str | None, str], list[tuple[str, tuple[float, float]]]]]:
    """(khóa phố → tên phố để hiển thị, (ngõ, phố) → [(số nhà, tọa độ)])."""
    rows = json.loads((DATA / "addresses.json").read_text(encoding="utf-8"))["rows"]
    names: dict[str, Counter] = {}
    for edge in graph_mod.load().edges:
        if edge.name and not LANE.match(_key(edge.name)) and edge.hw not in {"footway", "path", "steps"}:
            key = _key(edge.name)
            names.setdefault(key, Counter())[re.sub(r"^(?:Phố|Đường|phố|đường)\s+", "", edge.name)] += 1
    table: dict[tuple[str | None, str], list] = {}
    for row in rows:
        lane, street = _split_lane(_key(row["street"]))
        if street not in names:
            # OSM có lỗi gõ («ần Đại Nghĩa»): ghép với phố có tên kết thúc bằng đúng phần đó.
            fixed = [k for k in names if k.endswith(" " + street) or k.endswith(street)]
            if len(fixed) == 1:
                street = fixed[0]
            else:
                names.setdefault(street, Counter())[re.sub(r"^(?:Phố|Đường)\s+", "", row["street"])] += 1
        table.setdefault((lane, street), []).append((str(row["number"]), (float(row["lat"]), float(row["lon"]))))
    display = {key: counter.most_common(1)[0][0] for key, counter in names.items()}
    return display, table


def _streets_in(text: str) -> list[str]:
    display, _ = _data()
    padded = " " + text + " "
    found = [key for key in display if len(key) >= 4 and f" {key} " in padded]
    return sorted(found, key=len, reverse=True)


NUMBER = r"\d+[a-z]?"


def parse(text: str) -> Address | None:
    """«số 12 Tạ Quang Bửu», «12 phố Tạ Quang Bửu», «nhà 5 ngõ 40 Tạ Quang Bửu», «40/12 Tạ Quang Bửu». Không có
    tên phố, hoặc không có số nhà (chỉ có số ngõ), thì None."""
    key = _key(text)
    streets = _streets_in(key)
    if not streets:
        return None
    street = streets[0]
    head = key[: key.rfind(street)].strip()
    head = re.sub(r"\b(?:pho|duong)\s*$", "", head).strip()
    lane = None
    slash = re.search(rf"(?<![a-z0-9])({NUMBER})/({NUMBER})\s*$", head)
    if slash:  # 40/12 Tạ Quang Bửu: ngõ 40, nhà 12
        lane, number = slash[1], slash[2]
    else:
        lane_m = re.search(rf"\bngo\s*({NUMBER})\s*$", head)
        if lane_m:
            lane = lane_m[1]
            head = head[: lane_m.start()].strip()
        num = re.search(rf"(?:^|\s)(?:so\s*|nha\s*(?:so\s*)?)?({NUMBER})\s*$", head)
        if not num:
            return None
        number = num[1]
    display, _ = _data()
    return Address(number.upper(), lane.upper() if lane else None, street, display[street])


def _interpolate(rows: list[tuple[str, tuple[float, float]]], number: str) -> Located | None:
    for text, point in rows:
        if text.upper() == number:
            return Located(point)
    target = _number(number)
    if target is None:
        return None
    same = sorted((n, text, point) for text, point in rows
                  if (n := _number(text)) is not None and n % 2 == target % 2 and re.fullmatch(r"\d+[A-Z]?", text.upper()))
    if any(n == target for n, _, _ in same):  # «26» khi OSM chỉ có «26A»
        n, text, point = next(item for item in same if item[0] == target)
        return Located(point, f"theo số {text} trong OSM")
    below = [item for item in same if item[0] < target]
    above = [item for item in same if item[0] > target]
    if below and above and above[0][0] - below[-1][0] <= MAX_GAP:
        (n1, t1, p1), (n2, t2, p2) = below[-1], above[0]
        share = (target - n1) / (n2 - n1)
        point = (p1[0] + (p2[0] - p1[0]) * share, p1[1] + (p2[1] - p1[1]) * share)
        return Located(point, f"ước lượng giữa số {t1} và số {t2}")
    near = [item for item in (below[-1:] + above[:1]) if abs(item[0] - target) <= NEAR_GAP]
    if near:
        n, text, point = min(near, key=lambda item: abs(item[0] - target))
        return Located(point, f"lấy gần đúng theo số {text}")
    return None


def _lane_mouth(lane: str, street: str) -> tuple[float, float] | None:
    """Đầu ngõ: đỉnh của ngõ gần phố chính nhất."""
    world = graph_mod.load()
    lane_edges = [e for e in world.edges if e.name and _split_lane(_key(e.name)) == (lane.lower(), street)]
    street_pts = [p for e in world.edges if e.name and _key(e.name) == street for p in e.geom]
    if not lane_edges or not street_pts:
        return None
    ends = [p for e in lane_edges for p in (e.geom[0], e.geom[-1])]
    return min(ends, key=lambda p: min(dist_m(p, q) for q in street_pts))


def locate(address: Address) -> Located | None:
    _, table = _data()
    rows = table.get((address.lane.lower() if address.lane else None, address.street), [])
    found = _interpolate(rows, address.number) if rows else None
    if found:
        return found
    if address.lane:
        mouth = _lane_mouth(address.lane, address.street)
        if mouth:
            return Located(mouth, f"chưa có số nhà trong ngõ {address.lane} nên tính từ đầu ngõ")
    return None


def on_street(address: Address):
    """Bộ lọc cạnh của chính phố (hoặc ngõ) trong địa chỉ: điểm số nhà được nối thêm vào đó, để tuyến không bắt đầu
    bằng một lối đi bộ song song rồi quay lại (lối đó có thể không nối với ngõ ở gần nhà)."""
    lane = address.lane.lower() if address.lane else None

    def accept(edge) -> bool:
        if not edge.name:
            return False
        key = _key(edge.name)
        return _split_lane(key) == (lane, address.street) if lane else key == address.street
    return accept

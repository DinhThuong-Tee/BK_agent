"""Đồ thị đi bộ và tìm đường ngắn nhất (config/wayfinding/graph.json, dựng từ OSM).

Một điểm (tòa, cổng, ghim) được nối vào đồ thị ở điểm gần nhất trên một cạnh. Tòa thử nhiều điểm (các lối vào có
trong OSM; không có thì các đỉnh viền tòa và tâm tòa) rồi lấy tuyến ngắn nhất: nối theo tâm làm D9 đi vòng ra
khu phía sau (docs/wayfinding_plan.md).

Khuôn viên trường có tường: vào trong chỉ qua cổng (quyết định 16). OSM không vẽ tường quanh trường, nên dùng các mảnh
của vùng trường có cổng trên ranh giới (config/wayfinding/campus.json). Một điểm ở trong mảnh nào chỉ được nối vào lối
đi trong mảnh đó, điểm ở ngoài chỉ nối vào lối đi ngoài; cạnh đi từ ngoài vào trong mà không qua nút cổng bị bỏ (trừ
các cạnh ghi trong ``openings``).
"""
from __future__ import annotations

import heapq
import json
import math
from dataclasses import dataclass
from functools import lru_cache
from typing import Callable

from mcp_servers.services.wayfinding.places import DATA, LAT0, M_LAT, M_LON, Place, dist_m

FOOT_OK = {"yes", "designated", "permissive"}
SNAP_LIMIT_M = 120.0
MAX_CANDIDATES = 24
ANY_SIDE = "any"  # nối vào cạnh nào cũng được (cổng nằm ngay trên ranh giới)
WALL_MARGIN_M = 3.0


def _xy(lat: float, lon: float) -> tuple[float, float]:
    return (lon * M_LON, (lat - LAT0) * M_LAT)


def _inside(pt: tuple[float, float], ring: tuple[tuple[float, float], ...]) -> bool:
    lat, lon = pt
    inside = False
    for (la1, lo1), (la2, lo2) in zip(ring, ring[1:]):
        if (la1 > lat) != (la2 > lat) and lon < lo1 + (lat - la1) * (lo2 - lo1) / (la2 - la1):
            inside = not inside
    return inside


def _seg_m(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    (px, py), (ax, ay), (bx, by) = _xy(*p), _xy(*a), _xy(*b)
    dx, dy = bx - ax, by - ay
    span = dx * dx + dy * dy
    t = 0.0 if span == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / span))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


@dataclass(frozen=True, slots=True)
class Edge:
    a: str
    b: str
    length: float
    name: str
    hw: str
    geom: tuple[tuple[float, float], ...]
    cum: tuple[float, ...]  # độ dài cộng dồn tới từng đỉnh của geom


@dataclass(frozen=True, slots=True)
class Snap:
    point: tuple[float, float]      # điểm gốc (lối vào, đỉnh viền tòa, ghim…)
    on_edge: tuple[float, float]    # điểm gần nhất trên cạnh
    edge: int
    along: float                    # mét từ đầu a của cạnh tới on_edge
    gap: float                      # mét từ point tới on_edge (đi bộ ngoài đồ thị)


@dataclass(frozen=True, slots=True)
class Piece:
    """Một đoạn của tuyến: hình học theo chiều đi, tên đường, loại đường."""
    geom: tuple[tuple[float, float], ...]
    name: str
    hw: str
    length: float


@dataclass(frozen=True, slots=True)
class Route:
    pieces: tuple[Piece, ...]
    length: float
    start: tuple[float, float]
    end: tuple[float, float]


class Graph:
    def __init__(self, payload: dict, campus: dict | None = None) -> None:
        self.nodes = {nid: (n["lat"], n["lon"]) for nid, n in payload["nodes"].items()}
        self.areas: tuple[tuple[tuple[float, float], ...], ...] = tuple(
            tuple((float(a), float(b)) for a, b in area["ring"]) for area in (campus or {}).get("areas", ()))
        self.margin = float((campus or {}).get("margin_m", WALL_MARGIN_M))
        openings = {frozenset(map(str, pair)) for pair in (campus or {}).get("openings", ())}
        gates = {nid for nid, n in payload["nodes"].items() if n.get("gate")}
        node_side = {nid: self.side(p, self.margin) for nid, p in self.nodes.items()} if self.areas else {}
        self.sides: list[frozenset[int | None]] = []
        self.walls: list[tuple[str, str]] = []  # cạnh qua ranh giới không có cổng: bị bỏ
        self.blocked = {nid for nid, n in payload["nodes"].items()
                        if (n.get("gate") or {}).get("access") in {"no", "private"}
                        and (n.get("gate") or {}).get("foot") not in FOOT_OK}
        self.edges: list[Edge] = []
        self.adj: dict[str, list[int]] = {}
        for raw in payload["edges"]:
            geom = tuple((float(a), float(b)) for a, b in raw["geom"])
            cum = [0.0]
            for p, q in zip(geom, geom[1:]):
                cum.append(cum[-1] + dist_m(p, q))
            edge = Edge(str(raw["a"]), str(raw["b"]), cum[-1], raw.get("name") or "", raw.get("hw") or "", geom, tuple(cum))
            sides = frozenset({node_side.get(edge.a), node_side.get(edge.b)})
            if len(sides) > 1 and edge.a not in gates and edge.b not in gates and frozenset((edge.a, edge.b)) not in openings:
                self.walls.append((edge.a, edge.b))
                continue
            self.sides.append(sides)
            index = len(self.edges)
            self.edges.append(edge)
            self.adj.setdefault(edge.a, []).append(index)
            self.adj.setdefault(edge.b, []).append(index)
        self.main = self._main_component()
        # Lưới ô 50 m để tìm cạnh gần một điểm mà không duyệt hết mọi đoạn.
        self.cell = 50.0
        self.grid: dict[tuple[int, int], list[tuple[int, int]]] = {}
        for index, edge in enumerate(self.edges):
            for seg in range(len(edge.geom) - 1):
                (x1, y1), (x2, y2) = _xy(*edge.geom[seg]), _xy(*edge.geom[seg + 1])
                for cx in range(int(min(x1, x2) // self.cell), int(max(x1, x2) // self.cell) + 1):
                    for cy in range(int(min(y1, y2) // self.cell), int(max(y1, y2) // self.cell) + 1):
                        self.grid.setdefault((cx, cy), []).append((index, seg))

    def _main_component(self) -> frozenset[str]:
        """Các nút của thành phần liên thông lớn nhất. Đồ thị OSM có vài mảnh rời (đường nội bộ không nối ra ngoài):
        nối một điểm vào mảnh rời thì không tới được đâu, như Sân vận động từng nối vào một cạnh hai nút."""
        seen: set[str] = set()
        best: set[str] = set()
        for start in self.adj:
            if start in seen:
                continue
            part, stack = {start}, [start]
            while stack:
                node = stack.pop()
                for index in self.adj.get(node, ()):
                    edge = self.edges[index]
                    for other in (edge.a, edge.b):
                        if other not in part:
                            part.add(other)
                            stack.append(other)
            seen |= part
            if len(part) > len(best):
                best = part
        return frozenset(best)

    # ---- khuôn viên có tường -----------------------------------------------------------------------------------

    def side(self, point: tuple[float, float], margin: float = 0.0) -> int | None:
        """Mảnh khuôn viên có tường chứa điểm (cách ranh giới ít nhất ``margin`` mét), hoặc None nếu ở ngoài."""
        for i, ring in enumerate(self.areas):
            if _inside(point, ring) and (margin <= 0 or all(_seg_m(point, a, b) >= margin for a, b in zip(ring, ring[1:]))):
                return i
        return None

    # ---- nối điểm vào đồ thị ------------------------------------------------------------------------------------

    def snap(self, point: tuple[float, float], limit: float = SNAP_LIMIT_M,
             accept: Callable[[Edge], bool] | None = None, side: int | None | str = "point") -> Snap | None:
        """Điểm gần nhất trên một cạnh (chỉ các cạnh ``accept`` nhận, nếu có), trong ``limit`` mét.

        Chỉ nối vào cạnh cùng phía tường với ``side``: mặc định là phía của chính điểm đó; ``ANY_SIDE`` bỏ qua tường.
        Chỉ nối vào thành phần liên thông chính (``main``), không vào mảnh rời."""
        if side == "point":
            side = self.side(point)
        px, py = _xy(*point)
        reach = int(limit // self.cell) + 1
        cx0, cy0 = int(px // self.cell), int(py // self.cell)
        best: Snap | None = None
        seen: set[tuple[int, int]] = set()
        for cx in range(cx0 - reach, cx0 + reach + 1):
            for cy in range(cy0 - reach, cy0 + reach + 1):
                for key in self.grid.get((cx, cy), ()):
                    if key in seen:
                        continue
                    seen.add(key)
                    index, seg = key
                    edge = self.edges[index]
                    if edge.a not in self.main or (edge.a in self.blocked and edge.b in self.blocked) or (
                            accept and not accept(edge)):
                        continue
                    if side != ANY_SIDE and side not in self.sides[index]:
                        continue
                    a, b = edge.geom[seg], edge.geom[seg + 1]
                    (ax, ay), (bx, by) = _xy(*a), _xy(*b)
                    dx, dy = bx - ax, by - ay
                    span = dx * dx + dy * dy
                    t = 0.0 if span == 0 else max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / span))
                    qx, qy = ax + t * dx, ay + t * dy
                    gap = math.hypot(px - qx, py - qy)
                    if gap <= limit and (best is None or gap < best.gap):
                        on = (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
                        along = edge.cum[seg] + t * (edge.cum[seg + 1] - edge.cum[seg])
                        best = Snap(point, on, index, along, gap)
        return best

    def snaps_for(self, place: Place | None, point: tuple[float, float] | None = None) -> list[Snap]:
        """Các điểm nối của một mốc (lối vào; không có thì đỉnh viền tòa và tâm) hoặc của một điểm ghim."""
        side: int | None | str = "point"  # mỗi điểm theo phía của chính nó (ghim, lối vào)
        if place is None:
            points = [point] if point else []
        elif place.kind in {"gate", "gate_group"}:
            points = list(place.entrances) or [place.point]
            side = ANY_SIDE
        elif place.entrances:
            points = list(place.entrances)
        else:
            outline = list(place.outline[:-1]) if len(place.outline) > 3 else []
            if len(outline) > MAX_CANDIDATES:
                step = len(outline) / MAX_CANDIDATES
                outline = [outline[int(i * step)] for i in range(MAX_CANDIDATES)]
            points = [place.point, *outline]
            # Viền tòa sát tường có thể lệch ra ngoài ranh giới: cả tòa nối về phía chứa tâm tòa.
            side = self.side(place.point)
        snaps = [s for s in (self.snap(p, side=side) for p in points) if s]
        # Một điểm nối cho mỗi cạnh là đủ (cái gần cạnh nhất).
        by_edge: dict[int, Snap] = {}
        for s in snaps:
            if s.edge not in by_edge or s.gap < by_edge[s.edge].gap:
                by_edge[s.edge] = s
        return list(by_edge.values())

    # ---- tìm đường ---------------------------------------------------------------------------------------------

    def route(self, sources: list[Snap], targets: list[Snap]) -> Route | None:
        """Tuyến ngắn nhất từ một điểm nối bất kỳ của nguồn tới một điểm nối bất kỳ của đích (tính cả đoạn đi bộ
        ngoài đồ thị từ điểm gốc tới cạnh)."""
        if not sources or not targets:
            return None
        best_total = math.inf
        best: tuple | None = None
        # Cùng một cạnh: đi thẳng dọc cạnh.
        for s in sources:
            for t in targets:
                if s.edge == t.edge:
                    total = s.gap + abs(s.along - t.along) + t.gap
                    if total < best_total:
                        best_total, best = total, ("same", s, t)
        dist: dict[str, float] = {}
        prev: dict[str, tuple[str | None, int | None, Snap | None]] = {}
        heap: list[tuple[float, str]] = []
        for s in sources:
            edge = self.edges[s.edge]
            for node, cost in ((edge.a, s.gap + s.along), (edge.b, s.gap + edge.length - s.along)):
                if node in self.blocked:
                    continue
                if cost < dist.get(node, math.inf):
                    dist[node] = cost
                    prev[node] = (None, None, s)
                    heapq.heappush(heap, (cost, node))
        ends: dict[str, list[tuple[float, Snap]]] = {}
        for t in targets:
            edge = self.edges[t.edge]
            ends.setdefault(edge.a, []).append((t.along + t.gap, t))
            ends.setdefault(edge.b, []).append((edge.length - t.along + t.gap, t))
        while heap:
            cost, node = heapq.heappop(heap)
            if cost > dist.get(node, math.inf) or cost >= best_total:
                continue
            for extra, t in ends.get(node, ()):
                if cost + extra < best_total:
                    best_total, best = cost + extra, ("graph", node, t)
            for index in self.adj.get(node, ()):
                edge = self.edges[index]
                other = edge.b if edge.a == node else edge.a
                if other in self.blocked:
                    continue
                new = cost + edge.length
                if new < dist.get(other, math.inf):
                    dist[other] = new
                    prev[other] = (node, index, None)
                    heapq.heappush(heap, (new, other))
        if best is None:
            return None
        return self._build(best, prev, best_total)

    def _partial(self, edge: Edge, start: float, end: float) -> tuple[tuple[float, float], ...]:
        """Hình học của cạnh từ mét ``start`` tới mét ``end`` (có thể đi ngược chiều)."""
        forward = start <= end
        lo, hi = (start, end) if forward else (end, start)
        pts = [self._at(edge, lo)]
        pts += [p for p, c in zip(edge.geom, edge.cum) if lo < c < hi]
        pts.append(self._at(edge, hi))
        return tuple(pts if forward else reversed(pts))

    @staticmethod
    def _at(edge: Edge, along: float) -> tuple[float, float]:
        for i in range(len(edge.cum) - 1):
            if edge.cum[i] <= along <= edge.cum[i + 1]:
                span = edge.cum[i + 1] - edge.cum[i]
                t = 0.0 if span == 0 else (along - edge.cum[i]) / span
                a, b = edge.geom[i], edge.geom[i + 1]
                return (a[0] + t * (b[0] - a[0]), a[1] + t * (b[1] - a[1]))
        return edge.geom[-1]

    def _build(self, best: tuple, prev: dict, total: float) -> Route:
        pieces: list[Piece] = []

        def walk(a: tuple[float, float], b: tuple[float, float]) -> None:
            gap = dist_m(a, b)
            if gap > 0.5:
                pieces.append(Piece((a, b), "", "walk", gap))

        def along(edge: Edge, geom: tuple[tuple[float, float], ...]) -> None:
            length = sum(dist_m(p, q) for p, q in zip(geom, geom[1:]))
            if length > 0.5:
                pieces.append(Piece(geom, edge.name, edge.hw, length))

        if best[0] == "same":
            _, s, t = best
            edge = self.edges[s.edge]
            walk(s.point, s.on_edge)
            along(edge, self._partial(edge, s.along, t.along))
            walk(t.on_edge, t.point)
            return Route(tuple(pieces), total, s.point, t.point)

        _, last, t = best
        chain: list[tuple[str, int]] = []  # (node đi tới, cạnh) theo chiều ngược
        node = last
        source: Snap | None = None
        while True:
            parent, index, snap = prev[node]
            if snap is not None:
                source = snap
                break
            chain.append((node, index))
            node = parent
        first = node
        assert source is not None
        s_edge = self.edges[source.edge]
        walk(source.point, source.on_edge)
        along(s_edge, self._partial(s_edge, source.along, 0.0 if first == s_edge.a else s_edge.length))
        for to, index in reversed(chain):
            edge = self.edges[index]
            along(edge, edge.geom if to == edge.b else tuple(reversed(edge.geom)))
        t_edge = self.edges[t.edge]
        along(t_edge, self._partial(t_edge, 0.0 if last == t_edge.a else t_edge.length, t.along))
        walk(t.on_edge, t.point)
        return Route(tuple(pieces), total, source.point, t.point)


@lru_cache(maxsize=1)
def load() -> Graph:
    campus = DATA / "campus.json"
    return Graph(json.loads((DATA / "graph.json").read_text(encoding="utf-8")),
                 json.loads(campus.read_text(encoding="utf-8")) if campus.exists() else None)

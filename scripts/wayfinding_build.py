"""Dựng dữ liệu cho skill Chỉ đường từ bản trích OSM (offline, không gọi mạng).

    .\\.venv\\Scripts\\python.exe -X utf8 scripts/wayfinding_build.py

Đọc `data/wayfinding/osm_raw.json` và `data/wayfinding/old_ward.json` (tải bằng `scripts/wayfinding_fetch_osm.py`).
Ghi vào `config/wayfinding/`:

- `ward.json`: ranh giới phường Bách Khoa cũ (OSM relation 11367528, nguồn GADM, bản 2025-03-01);
- `graph.json`: đồ thị đi bộ đã rút gọn (nút là ngã rẽ/cổng, cạnh mang hình học, độ dài, tên đường);
- `basemap.json`: hình khối nhà, đường, mặt nước, sân bãi để vẽ nền;
- `addresses.json`: số nhà có trong OSM trong phạm vi phường (cộng vùng đệm);
- `places.yaml`: tòa và mốc trong phường. Chủ dự án duyệt file này: các trường sửa tay (`aliases`, `levels`,
  `name`, `reviewed`, `note`, `hidden`) được giữ nguyên khi dựng lại; tọa độ và lối vào lấy lại từ OSM.

Dữ liệu © OpenStreetMap contributors (ODbL).
"""

from __future__ import annotations

import json
import math
import re
from collections import defaultdict
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]
RAW = ROOT / "data" / "wayfinding" / "osm_raw.json"
WARD_RAW = ROOT / "data" / "wayfinding" / "old_ward.json"
CAMPUS_RAW = ROOT / "data" / "wayfinding" / "campus_raw.json"
OUT = ROOT / "config" / "wayfinding"
CAMPUS_GATE_M = 15.0   # một mảnh của vùng trường «có tường» khi có nút cổng OSM cách ranh giới ≤ 15 m
WALL_MARGIN_M = 3.0    # ranh giới OSM lệch vài mét so với tường thật: nút cách ranh giới < 3 m coi là ở ngoài
# Cạnh qua ranh giới trường không có nút cổng nhưng vẫn cho đi (cặp nút OSM, lý do). Cạnh khác như vậy bị coi là tường.
CAMPUS_OPENINGS = (
    ((12045346397, 12045346394), "đường nội bộ duy nhất của khu TC, Nhà thi đấu (từ cổng bể bơi ra góc đông nam); "
                                 "chặn thì ba mốc không tới được. Chờ chủ dự án xác nhận đầu đông nam có cổng"),
)

LAT0, LON0 = 21.0045, 105.8465
M_LAT = 111_320.0
M_LON = 111_320.0 * math.cos(math.radians(LAT0))

WARD_BUFFER_M = 60.0  # nhận cả nhà mặt phố nằm ngay trên đường ranh giới

WALK_EXCLUDE = {"construction", "proposed", "motorway", "motorway_link", "raceway", "bus_guideway", "elevator"}
FOOT_OK = {"yes", "designated", "permissive", "destination"}
HUST_KINDS = {"university", "dormitory"}
MANUAL_KEYS = ("name", "code", "aliases", "levels", "reviewed", "note", "hidden", "campus")


def keep_manual(item: dict, prev: dict | None) -> None:
    """Trường sửa tay của bản trước; lối vào đặt tay (trang duyệt, `entrances_manual: true`) thay lối vào OSM."""
    if not prev:
        return
    for k in MANUAL_KEYS:
        if k in prev:
            item[k] = prev[k]
    if prev.get("entrances_manual"):
        item["entrances"] = prev.get("entrances") or []
        item["entrances_manual"] = True


def xy(lat: float, lon: float) -> tuple[float, float]:
    return ((lon - LON0) * M_LON, (lat - LAT0) * M_LAT)


def dist_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    ax, ay = xy(*a)
    bx, by = xy(*b)
    return math.hypot(ax - bx, ay - by)


def r6(v: float) -> float:
    return round(v, 6)


# ---- hình học ----------------------------------------------------------------------------------------------


def assemble_rings(ways: list[list[tuple[float, float]]]) -> list[list[tuple[float, float]]]:
    """Nối các way rời (mỗi way là danh sách (lat, lon)) thành các vòng khép kín."""
    pending = [list(w) for w in ways if len(w) >= 2]
    rings: list[list[tuple[float, float]]] = []
    while pending:
        ring = pending.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, w in enumerate(pending):
                if w[0] == ring[-1]:
                    ring += w[1:]
                elif w[-1] == ring[-1]:
                    ring += w[-2::-1]
                elif w[-1] == ring[0]:
                    ring = w[:-1] + ring
                elif w[0] == ring[0]:
                    ring = w[:0:-1] + ring
                else:
                    continue
                pending.pop(i)
                changed = True
                break
        if ring[0] != ring[-1]:
            ring.append(ring[0])
        rings.append(ring)
    return rings


def point_in_ring(pt: tuple[float, float], ring: list[tuple[float, float]]) -> bool:
    lat, lon = pt
    inside = False
    for (la1, lo1), (la2, lo2) in zip(ring, ring[1:]):
        if (la1 > lat) != (la2 > lat):
            cross = lo1 + (lat - la1) * (lo2 - lo1) / (la2 - la1)
            if lon < cross:
                inside = not inside
    return inside


def seg_dist_m(p: tuple[float, float], a: tuple[float, float], b: tuple[float, float]) -> float:
    px, py = xy(*p)
    ax, ay = xy(*a)
    bx, by = xy(*b)
    dx, dy = bx - ax, by - ay
    if dx == dy == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, ((px - ax) * dx + (py - ay) * dy) / (dx * dx + dy * dy)))
    return math.hypot(px - ax - t * dx, py - ay - t * dy)


def build_campus(raw: dict, graph: dict) -> dict:
    """Các mảnh của vùng trường (OSM relation trong campus_raw.json) có cổng trên ranh giới: vào trong phải qua cổng.

    Mảnh không có cổng nào trong OSM (sân vận động, KTX A2…) không bị coi là có tường: không biết lối vào ở đâu.
    In ra các cạnh đồ thị đi từ ngoài vào sâu trong một mảnh có tường mà không qua nút cổng (dữ liệu cần xem lại)."""
    relation = next(e for e in raw["elements"] if e["type"] == "relation")
    ways = [[(g["lat"], g["lon"]) for g in m["geometry"]] for m in relation["members"]
            if m["type"] == "way" and m.get("role") == "outer" and m.get("geometry")]
    gates = {nid: (n["lat"], n["lon"]) for nid, n in graph["nodes"].items() if n.get("gate")}
    walled = []
    for ring in assemble_rings(ways):
        near = sorted(nid for nid, p in gates.items()
                      if any(seg_dist_m(p, a, b) <= CAMPUS_GATE_M for a, b in zip(ring, ring[1:])))
        if near:
            walled.append({"gates": near, "ring": [[r6(a), r6(b)] for a, b in ring]})

    def side(p: tuple[float, float]) -> int | None:
        for i, w in enumerate(walled):
            ring = [tuple(x) for x in w["ring"]]
            if point_in_ring(p, ring) and all(seg_dist_m(p, a, b) >= WALL_MARGIN_M for a, b in zip(ring, ring[1:])):
                return i
        return None

    opened = {frozenset(pair) for pair, _ in CAMPUS_OPENINGS}
    walls = 0
    for e in graph["edges"]:
        a, b = graph["nodes"][str(e["a"])], graph["nodes"][str(e["b"])]
        if a.get("gate") or b.get("gate") or frozenset((e["a"], e["b"])) in opened:
            continue
        if side((a["lat"], a["lon"])) != side((b["lat"], b["lon"])):
            walls += 1
            print(f"  tường: cạnh {e['a']}–{e['b']} ({e['hw']} {e['name'] or '-'}) qua ranh giới trường không có cổng")
    print(f"campus: {len(walled)} mảnh có cổng (relation {relation['id']}), {walls} cạnh coi là tường, "
          f"{len(CAMPUS_OPENINGS)} lối mở ghi tay")
    return {"relation": relation["id"], "name": relation.get("tags", {}).get("name", ""),
            "margin_m": WALL_MARGIN_M, "areas": walled,
            "openings": [[a, b] for (a, b), _ in CAMPUS_OPENINGS],
            "openings_note": [why for _, why in CAMPUS_OPENINGS]}


def in_ward(pt: tuple[float, float], rings: list[list[tuple[float, float]]], buffer_m: float = 0.0) -> bool:
    if any(point_in_ring(pt, r) for r in rings):
        return True
    if buffer_m <= 0:
        return False
    return any(seg_dist_m(pt, a, b) <= buffer_m for r in rings for a, b in zip(r, r[1:]))


def centroid(ring: list[tuple[float, float]]) -> tuple[float, float]:
    pts = [xy(*p) for p in ring]
    area = cx = cy = 0.0
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        c = x1 * y2 - x2 * y1
        area += c
        cx += (x1 + x2) * c
        cy += (y1 + y2) * c
    if abs(area) < 1e-9:
        lat = sum(p[0] for p in ring) / len(ring)
        lon = sum(p[1] for p in ring) / len(ring)
        return lat, lon
    cx /= 3 * area
    cy /= 3 * area
    return LAT0 + cy / M_LAT, LON0 + cx / M_LON


def geom(element: dict) -> list[tuple[float, float]]:
    return [(g["lat"], g["lon"]) for g in element.get("geometry") or [] if g]


def outer_ring(element: dict) -> list[tuple[float, float]]:
    if element["type"] == "way":
        return geom(element)
    ways = [[(g["lat"], g["lon"]) for g in m.get("geometry") or [] if g]
            for m in element.get("members", []) if m["type"] == "way" and m.get("role") == "outer"]
    rings = assemble_rings(ways)
    return max(rings, key=len) if rings else []


# ---- dữ liệu ------------------------------------------------------------------------------------------------


def load() -> tuple[list[dict], list[list[tuple[float, float]]], str]:
    raw = json.loads(RAW.read_text(encoding="utf-8"))
    ward = json.loads(WARD_RAW.read_text(encoding="utf-8"))
    relation = next(e for e in ward["elements"] if e["type"] == "relation")
    ways = [[(g["lat"], g["lon"]) for g in m["geometry"]] for m in relation["members"]
            if m["type"] == "way" and m.get("role") == "outer"]
    return raw["elements"], assemble_rings(ways), raw.get("osm3s", {}).get("timestamp_osm_base", "")


def walkable(tags: dict) -> bool:
    hw = tags.get("highway")
    if not hw or hw in WALK_EXCLUDE or tags.get("area") == "yes" and hw not in {"pedestrian", "footway"}:
        return False
    if tags.get("foot") == "no":
        return False
    if tags.get("access") in {"no", "private"} and tags.get("foot") not in FOOT_OK:
        return False
    return True


def build_graph(elements: list[dict]) -> dict:
    nodes_info = {e["id"]: e for e in elements if e["type"] == "node"}
    ways = [e for e in elements if e["type"] == "way" and walkable(e.get("tags", {}))]
    use = defaultdict(int)
    coord: dict[int, tuple[float, float]] = {}
    for w in ways:
        for nid, g in zip(w["nodes"], w["geometry"]):
            use[nid] += 1
            coord[nid] = (g["lat"], g["lon"])
        use[w["nodes"][0]] += 1
        use[w["nodes"][-1]] += 1

    def gate_of(nid: int) -> dict | None:
        t = nodes_info.get(nid, {}).get("tags", {})
        if t.get("barrier") in {"gate", "lift_gate", "swing_gate"} or "entrance" in t:
            return {k: t[k] for k in ("barrier", "access", "foot", "entrance", "name") if k in t}
        return None

    keep = {nid for nid, n in use.items() if n >= 2} | {nid for nid in use if gate_of(nid)}
    edges = []
    for w in ways:
        t = w["tags"]
        seq = list(zip(w["nodes"], w["geometry"]))
        start = 0
        for i in range(1, len(seq)):
            if seq[i][0] in keep or i == len(seq) - 1:
                part = seq[start:i + 1]
                pts = [(p["lat"], p["lon"]) for _, p in part]
                length = sum(dist_m(a, b) for a, b in zip(pts, pts[1:]))
                if length > 0:
                    edges.append({
                        "a": part[0][0], "b": part[-1][0], "len": round(length, 1),
                        "name": t.get("name", ""), "hw": t["highway"],
                        "geom": [[r6(a), r6(b)] for a, b in pts],
                    })
                start = i
    node_ids = {e["a"] for e in edges} | {e["b"] for e in edges}
    nodes = {}
    for nid in sorted(node_ids):
        lat, lon = coord[nid]
        item: dict = {"lat": r6(lat), "lon": r6(lon)}
        g = gate_of(nid)
        if g:
            item["gate"] = g
        nodes[str(nid)] = item
    return {"nodes": nodes, "edges": edges}


def build_basemap(elements: list[dict], rings: list[list[tuple[float, float]]]) -> dict:
    def poly(e: dict) -> list[list[float]]:
        return [[round(a, 6), round(b, 6)] for a, b in outer_ring(e)]

    out: dict = {"ward": [[[r6(a), r6(b)] for a, b in r] for r in rings],
                 "buildings": [], "roads": [], "water": [], "green": [], "pitches": []}
    for e in elements:
        t = e.get("tags", {})
        if e["type"] not in {"way", "relation"}:
            continue
        if "building" in t:
            p = poly(e)
            if len(p) >= 4:
                out["buildings"].append({"id": f"{e['type'][0]}{e['id']}", "name": t.get("name", ""), "kind": t["building"], "poly": p})
        elif "highway" in t and e["type"] == "way" and t["highway"] not in WALK_EXCLUDE:
            out["roads"].append({"hw": t["highway"], "name": t.get("name", ""), "line": [[r6(a), r6(b)] for a, b in geom(e)]})
        elif t.get("natural") == "water" or t.get("water"):
            out["water"].append({"name": t.get("name", ""), "poly": poly(e)})
        elif t.get("leisure") in {"pitch", "stadium", "track", "sports_centre"}:
            out["pitches"].append({"name": t.get("name", ""), "poly": poly(e)})
        elif t.get("leisure") in {"park", "garden"} or t.get("landuse") in {"grass", "recreation_ground", "village_green"}:
            out["green"].append({"name": t.get("name", ""), "poly": poly(e)})
    return out


def build_addresses(elements: list[dict], rings: list[list[tuple[float, float]]]) -> list[dict]:
    rows = []
    for e in elements:
        t = e.get("tags", {})
        if "addr:housenumber" not in t or not t.get("addr:street"):
            continue
        if e["type"] == "node":
            pt = (e["lat"], e["lon"])
        else:
            ring = outer_ring(e)
            if not ring:
                continue
            pt = centroid(ring)
        if not in_ward(pt, rings, WARD_BUFFER_M):
            continue
        rows.append({"street": t["addr:street"], "number": t["addr:housenumber"], "lat": r6(pt[0]), "lon": r6(pt[1]),
                     "osm": f"{e['type'][0]}{e['id']}"})
    rows.sort(key=lambda r: (r["street"], r["number"]))
    return rows


BUILDING_CODE = re.compile(r"^(?:Nhà\s+|Tòa\s+|Toà\s+)?([A-Z]{1,2}\d{0,2}[a-z]?(?:-\d+)?(?:bis)?)$", re.I)


def code_of(name: str) -> str | None:
    m = BUILDING_CODE.match(re.sub(r"^Ký túc xá\s+", "", name.strip()))
    return m.group(1).upper().replace("BIS", "bis") if m else None


def build_places(elements: list[dict], rings: list[list[tuple[float, float]]], previous: dict) -> dict:
    nodes_tags = {e["id"]: e.get("tags", {}) for e in elements if e["type"] == "node"}
    buildings = []
    for e in elements:
        t = e.get("tags", {})
        if e["type"] not in {"way", "relation"} or "building" not in t or not t.get("name"):
            continue
        ring = outer_ring(e)
        if len(ring) < 4:
            continue
        c = centroid(ring)
        if not in_ward(c, rings):
            continue
        entrances = []
        if e["type"] == "way":
            for nid, g in zip(e["nodes"], e["geometry"]):
                nt = nodes_tags.get(nid, {})
                if "entrance" in nt:
                    entrances.append({"lat": r6(g["lat"]), "lon": r6(g["lon"]), "kind": nt["entrance"], "osm": f"n{nid}"})
        buildings.append((e, t, ring, c, entrances))

    # Đơn vị (Ban Đào tạo, các trường/khoa…) là node có tên nằm trong một tòa: gắn vào tòa đó.
    units: dict[str, list[str]] = defaultdict(list)
    for e in elements:
        t = e.get("tags", {})
        if e["type"] != "node" or not t.get("name") or "highway" in t or "barrier" in t or "entrance" in t:
            continue
        for b, bt, ring, _c, _en in buildings:
            if point_in_ring((e["lat"], e["lon"]), ring):
                units[f"{b['type'][0]}{b['id']}"].append(t["name"])
                break

    old = {p["osm"]: p for p in previous.get("places", [])}
    places = []
    for e, t, ring, c, entrances in buildings:
        osm = f"{e['type'][0]}{e['id']}"
        name = t["name"]
        operator = t.get("operator", "")
        campus = t.get("building") in HUST_KINDS or "Bách khoa" in operator or "Bách Khoa" in operator
        item: dict = {
            "osm": osm,
            "name": name,
            "code": code_of(name),
            "aliases": [],
            "kind": "building",
            "campus": campus,
            "levels": int(t["building:levels"]) if str(t.get("building:levels", "")).isdigit() else None,
            "lat": r6(c[0]),
            "lon": r6(c[1]),
            "entrances": entrances,
            "units": sorted(set(units.get(osm, []))),
            "reviewed": False,
        }
        keep_manual(item, old.get(osm))
        places.append(item)

    # Mốc không phải nhà: sân, bể bơi, hồ, chợ, điểm buýt, cổng… có tên, trong phường.
    for e in elements:
        t = e.get("tags", {})
        name = t.get("name")
        if not name or "building" in t:
            continue
        kind = None
        if t.get("highway") == "bus_stop":
            kind = "bus_stop"
        elif t.get("leisure") in {"stadium", "pitch", "sports_centre", "swimming_pool", "park"}:
            kind = "landmark"
        elif t.get("natural") == "water" or t.get("amenity") in {"marketplace", "fountain", "clinic", "townhall", "school", "kindergarten"}:
            kind = "landmark"
        elif t.get("barrier") == "gate":
            kind = "gate"
        if not kind:
            continue
        if e["type"] == "node":
            c = (e["lat"], e["lon"])
        else:
            ring = outer_ring(e)
            if len(ring) < 3:
                continue
            c = centroid(ring)
        if not in_ward(c, rings, WARD_BUFFER_M if kind == "bus_stop" else 0.0):
            continue
        osm = f"{e['type'][0]}{e['id']}"
        item = {"osm": osm, "name": name, "code": None, "aliases": [], "kind": kind, "campus": False,
                "levels": None, "lat": r6(c[0]), "lon": r6(c[1]), "entrances": [], "units": [], "reviewed": False}
        keep_manual(item, old.get(osm))
        places.append(item)

    # Mốc thêm tay (không có trong OSM, ví dụ tên cổng) giữ nguyên.
    manual = [p for p in previous.get("places", []) if str(p.get("osm", "")).startswith("manual:")]
    places.extend(manual)
    places.sort(key=lambda p: (not p["campus"], p["kind"], p["code"] or "~", p["name"]))
    return {"places": places}


def main() -> None:
    elements, rings, base = load()
    OUT.mkdir(parents=True, exist_ok=True)
    meta = {"source": "© OpenStreetMap contributors (ODbL)", "osm_base": base,
            "ward": "Phường Bách Khoa (cũ), OSM relation 11367528 (GADM), bản 2025-03-01"}

    graph = build_graph(elements)
    basemap = build_basemap(elements, rings)
    addresses = build_addresses(elements, rings)
    places_path = OUT / "places.yaml"
    previous = yaml.safe_load(places_path.read_text(encoding="utf-8")) if places_path.exists() else {}
    places = build_places(elements, rings, previous or {})

    def dump(name: str, payload: dict | list) -> None:
        body = {"meta": meta, **payload} if isinstance(payload, dict) else {"meta": meta, "rows": payload}
        (OUT / name).write_text(json.dumps(body, ensure_ascii=False, separators=(",", ":")), encoding="utf-8")

    dump("ward.json", {"rings": basemap["ward"]})
    dump("graph.json", graph)
    dump("basemap.json", basemap)
    dump("addresses.json", addresses)
    dump("campus.json", build_campus(json.loads(CAMPUS_RAW.read_text(encoding="utf-8")), graph))
    header = (
        "# Tòa và mốc cho skill Chỉ đường, dựng bằng scripts/wayfinding_build.py từ OSM (© OpenStreetMap contributors).\n"
        "# Sửa tay được (giữ nguyên khi dựng lại): name, code, aliases, levels, reviewed, note, hidden, campus; entrances khi có\n"
        "# entrances_manual: true (lối vào đặt ở trang duyệt, scripts/wayfinding_review.py).\n"
        "# Mốc không có trong OSM: thêm mục có osm: \"manual:<tên>\" (giữ nguyên khi dựng lại).\n"
        f"# OSM base: {base}\n"
    )
    places_path.write_text(header + yaml.safe_dump(places, allow_unicode=True, sort_keys=False, width=120), encoding="utf-8")

    p = places["places"]
    print(f"graph: {len(graph['nodes'])} nút, {len(graph['edges'])} cạnh")
    print(f"basemap: {len(basemap['buildings'])} nhà, {len(basemap['roads'])} đường")
    print(f"addresses: {len(addresses)} số nhà trong phạm vi")
    print(f"places: {len(p)} (campus {sum(1 for x in p if x['campus'])}, có lối vào {sum(1 for x in p if x['entrances'])})")
    for f in ("ward.json", "graph.json", "basemap.json", "addresses.json", "campus.json", "places.yaml"):
        print(f"  {f}: {(OUT / f).stat().st_size // 1024} KB")


if __name__ == "__main__":
    main()

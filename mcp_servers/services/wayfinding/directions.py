"""/chiduong: chỉ đường đi bộ trong phường Bách Khoa cũ, trả lời bằng chữ (docs/wayfinding_plan.md, bước W1).

Chỉ đọc dữ liệu trong config/wayfinding/ (OSM); không gọi dịch vụ bản đồ nào. Link Google Maps chỉ là link để sinh
viên tự bấm. Trong tòa nhà chỉ nói tầng và phòng (chủ dự án, 2026-12-02).
"""
from __future__ import annotations

import itertools
import logging
import math
import re
from urllib.parse import urlencode

from app.core import progress
from app.core.routing_text import fold
from mcp_servers.services.wayfinding import graph as graph_mod
from mcp_servers.services.wayfinding import addresses, next_class, places, render
from mcp_servers.services.wayfinding.graph import Piece, Route
from mcp_servers.services.wayfinding.places import Destination, Place, dist_m

log = logging.getLogger(__name__)

USAGE = "«chỉ đường đến <tòa hoặc phòng> từ <nơi bạn đang đứng>», ví dụ «chỉ đường đến D3-5-301 từ cổng Parabol»"
WALK_M_PER_MIN = 75.0  # 4,5 km/h
CREDIT = "Bản đồ © OpenStreetMap contributors; vị trí tòa và lối vào lấy từ OSM, có thể lệch vài mét."
SCOPE = "Mình chỉ chỉ đường đi bộ trong phường Bách Khoa (ranh giới cũ: khuôn viên Bách khoa, Tạ Quang Bửu, Trần Đại Nghĩa, Lê Thanh Nghị)."
PIN = re.compile(r"(?<![\d.])(2[01]\.\d{3,})\s*,\s*(105\.\d{3,})(?![\d.])")
SPLIT = re.compile(r"(?i)(?<![\w])(từ|tu|đang đứng ở|dang dung o|đang ở|dang o|đến|den|tới|toi|vào|vao|sang)(?![\w])")
ORIGIN_WORDS = {"từ", "tu", "đang đứng ở", "dang dung o", "đang ở", "dang o"}
# Chữ đệm ở đầu và cuối đoạn đích/điểm đi khi sinh viên gõ câu thường (route từ khóa, W4): «chỉ đường cho mình đến
# D9 từ cổng Parabol với», «làm sao để đi tới thư viện thế nào».
FILLER = re.compile(r"(?i)^(?:chỉ dẫn đường|chỉ đường|chi duong|chỉ lối|chi loi|đường đi|duong di|đường|duong|"
                    r"làm thế nào để|lam the nao de|làm thế nào|lam the nao|làm sao để|lam sao de|làm sao|lam sao|"
                    r"cách|cach|để|de|đi bộ|di bo|đi|di|chạy|chay|sang|ra|qua|cho|giúp|giup|hãy|hay|bạn ơi|ban oi|"
                    r"tôi|toi|mình|minh|em|đang đứng ở|dang dung o|đang đứng|dang dung|đang ở|dang o|ở|o|"
                    r"với|voi|nhé|nhe)\s+")
TAIL = re.compile(r"(?i)\s+(?:như thế nào|nhu the nao|thế nào|the nao|như nào|nhu nao|ntn|kiểu gì|kieu gi|đường nào|"
                  r"duong nao|lối nào|loi nao|hướng nào|huong nao|bằng cách nào|bang cach nao|ra sao|mất bao lâu|"
                  r"mat bao lau|bao xa|xa không|xa khong|với|voi|ạ|nhé|nhe|nha|nhỉ|vậy|vay|được không|duoc khong|"
                  r"được ko|đc ko|không|khong|ko|đi bộ|di bo|đi|di|giúp (?:tôi|mình|em)|giup (?:toi|minh|em)|"
                  r"cho (?:tôi|mình|em)|cho (?:toi|minh|em)|thì|thi|là|phải|phai|chỉ đường|chi duong)$")
ADDRESS = re.compile(r"(?i)(?:^|\s)(?:số\s*)?\d+[a-z]?\s*(?:/\s*\d+)?\s+(?:ngõ|ngo|phố|pho|đường|duong|tạ|ta|trần|tran|lê|le|đại|dai|giải|giai)")


def split(args: str) -> tuple[str, str]:
    """(đích, điểm đi) từ «D3-5 301 từ cổng Parabol», «từ thư viện đến D9», «đến C7 từ B5».

    Gõ không dấu, chữ tách cũng là chữ trong tên: «tu» là «tử» (Trường Điện - Điện tử), «sang» là «sáng» (Trung
    tâm Sáng tạo), «toi» là «tôi». Cách tách thường không nhận ra đích thì thử giữ một số chữ không dấu đó lại trong
    đoạn chữ, ít chữ nhất trước, và lấy cách đầu tiên mà đích và điểm đi (nếu có) đều nhận ra được."""
    parts = SPLIT.split(args)
    first = _split_parts(parts, frozenset())
    unaccented = [i for i in range(1, len(parts), 2) if fold(parts[i]) == parts[i].lower()]
    if not unaccented or len(unaccented) > 6 or _resolves(*first):
        return first
    for size in range(1, len(unaccented) + 1):
        for kept in itertools.combinations(unaccented, size):
            reading = _split_parts(parts, frozenset(kept))
            if _resolves(*reading):
                return reading
    return first


def _split_parts(parts: list[str], kept: frozenset[int]) -> tuple[str, str]:
    dest, origin, current = [parts[0]], [], None
    for i in range(1, len(parts), 2):
        word, text = parts[i].lower(), parts[i + 1]
        if i in kept:   # chữ của tên, không phải chữ tách: nối vào đoạn đang đọc
            (current if current is not None else dest).append(parts[i] + text)
            continue
        current = origin if word in ORIGIN_WORDS else dest
        current.append(text)
    return _clean(" ".join(dest)), _clean(" ".join(origin))


def _resolves(target: str, origin: str) -> bool:
    if not target or places.find(target) is None:
        return False
    return not origin or any(locate(origin)) or addresses.parse(origin) is not None


def _clean(text: str) -> str:
    text = re.sub(r"\s+", " ", text).strip(" ,.;:?!")
    for _ in range(8):
        cleaned = TAIL.sub("", FILLER.sub("", text)).strip(" ,.;:?!")
        if cleaned == text:
            break
        text = cleaned
    return text


# ---- chỉ dẫn từng bước -----------------------------------------------------------------------------------------

def _bearing(a: tuple[float, float], b: tuple[float, float]) -> float:
    dy = (b[0] - a[0]) * places.M_LAT
    dx = (b[1] - a[1]) * places.M_LON
    return math.degrees(math.atan2(dx, dy)) % 360


def _end_bearing(geom: tuple[tuple[float, float], ...], tail: bool) -> float | None:
    """Hướng đi ở 15 m cuối (tail) hoặc 15 m đầu của một đoạn."""
    pts = list(reversed(geom)) if tail else list(geom)
    base, acc = pts[0], 0.0
    for p, q in zip(pts, pts[1:]):
        acc += dist_m(p, q)
        if acc >= 15:
            return _bearing(q, base) if tail else _bearing(base, q)
    if dist_m(pts[0], pts[-1]) < 1:
        return None
    return _bearing(pts[-1], base) if tail else _bearing(base, pts[-1])


def _turn(before: float | None, after: float | None) -> str:
    if before is None or after is None:
        return "Đi tiếp"
    delta = (after - before + 540) % 360 - 180
    if abs(delta) < 30:
        return "Đi thẳng"
    if abs(delta) > 150:
        return "Quay lại"
    side = "phải" if delta > 0 else "trái"
    return f"Rẽ {side}" if abs(delta) >= 60 else f"Chếch {side}"


def _street(piece: Piece) -> str:
    if piece.name:
        return piece.name
    return {"footway": "lối đi bộ", "path": "lối đi bộ", "pedestrian": "lối đi bộ", "steps": "bậc thang",
            "cycleway": "lối đi bộ", "service": "đường nội bộ", "residential": "ngõ", "walk": "lối đi bộ"}.get(piece.hw, "đường")


def _metres(value: float) -> str:
    step = 10 if value >= 100 else 5
    return f"{max(step, int(round(value / step)) * step)} m"


TURN_SPLIT_DEG = 45.0
MIN_STEP_M = 12.0


def _groups(route: Route) -> list[tuple[str, list[Piece]]]:
    """Gộp các đoạn liền nhau thành bước: cùng tên đường và không có chỗ rẽ rõ (≥ 45°) thì chung một bước; đoạn
    ngắn dưới 12 m nhập vào bước đang đi."""
    groups: list[tuple[str, list[Piece]]] = []
    for piece in route.pieces:
        name = _street(piece)
        if groups:
            # Đo hướng như lúc viết chữ (15 m cuối của cả bước), để không có bước «Đi thẳng, đi tiếp …».
            before = _end_bearing(_geom(groups[-1][1]), tail=True)
            after = _end_bearing(piece.geom, tail=False)
            bend = 0.0 if before is None or after is None else abs((after - before + 540) % 360 - 180)
            if piece.length < MIN_STEP_M or (groups[-1][0] == name and bend < TURN_SPLIT_DEG):
                groups[-1][1].append(piece)
                continue
            if sum(p.length for p in groups[-1][1]) < MIN_STEP_M:
                groups[-1] = (name, groups[-1][1] + [piece])
                continue
        groups.append((name, [piece]))
    return groups


def _geom(pieces: list[Piece]) -> tuple[tuple[float, float], ...]:
    pts: list[tuple[float, float]] = []
    for piece in pieces:
        pts.extend(piece.geom if not pts else piece.geom[1:])
    return tuple(pts)


def _near_line(point: tuple[float, float], line: tuple[tuple[float, float], ...], limit: float) -> bool:
    return any(dist_m(point, p) <= limit for p in line)


GATE_PASS_M = 15.0


def steps(route: Route, dest: Destination, origin: Place | None = None) -> list[str]:
    groups = _groups(route)
    gates = places.gates()
    # Cổng là nơi xuất phát hay đích (kể cả một cổng trong nhóm, như hai cổng Đại Cồ Việt) thì không nói «qua cổng».
    used: set[str] = {p.osm for p in (origin, dest.place) if p is not None}
    for p in (origin, dest.place):
        if p is not None and p.kind == "gate_group":
            used |= {g.osm for g in gates if any(dist_m(g.point, e) < 5 for e in p.entrances)}
    lines: list[str] = []
    previous: tuple[str, tuple[tuple[float, float], ...]] | None = None
    for name, pieces in groups:
        geom = _geom(pieces)
        length = sum(p.length for p in pieces)
        # Cổng có nhiều lối qua (cổng Trần Đại Nghĩa gộp hai cụm nút OSM) thì đo tới lối gần nhất.
        gate = next((g for g in gates if g.osm not in used
                     and any(_near_line(p, geom, GATE_PASS_M) for p in (g.point, *g.entrances))), None)
        via = ""
        if gate:
            used.add(gate.osm)
            via = f", qua {gate.name}"
        if previous is None:
            lines.append(f"Đi theo {name} khoảng {_metres(length)}{via}.")
        else:
            turn = _turn(_end_bearing(previous[1], tail=True), _end_bearing(geom, tail=False))
            if previous[0] == name:
                lines.append(f"{turn}, đi tiếp {name} khoảng {_metres(length)}{via}.")
            else:
                lines.append(f"{turn} vào {name}, đi khoảng {_metres(length)}{via}.")
        previous = (name, geom)
    lines.append(arrival(dest))
    return lines


def arrival(dest: Destination) -> str:
    place = dest.place
    text = f"Tới {place.label}."
    if dest.room and dest.floor:
        text += f" Phòng {dest.room} ở tầng {dest.floor}."
        if place.levels and dest.floor > place.levels:
            text += f" (OSM ghi {place.label} có {place.levels} tầng; bạn kiểm tra lại số phòng.)"
    elif dest.room:
        text += f" Tìm phòng {dest.room} trong tòa."
    return text


# ---- trả lời ---------------------------------------------------------------------------------------------------

def maps_link(origin: tuple[float, float], target: tuple[float, float]) -> str:
    query = urlencode({"api": 1, "origin": f"{origin[0]:.6f},{origin[1]:.6f}",
                       "destination": f"{target[0]:.6f},{target[1]:.6f}", "travelmode": "walking"})
    return f"https://www.google.com/maps/dir/?{query}"


def _title(dest: Destination) -> str:
    name = dest.place.label
    if dest.room:
        return f"{name}, phòng {dest.room}" + (f" (tầng {dest.floor})" if dest.floor else "")
    return name


def _in_scope(point: tuple[float, float]) -> bool:
    rings = places.ward_rings()
    if any(_inside(point, ring) for ring in rings):
        return True
    return any(dist_m(point, p) <= 150 for ring in rings for p in ring)


def _inside(pt: tuple[float, float], ring: tuple[tuple[float, float], ...]) -> bool:
    lat, lon = pt
    inside = False
    for (la1, lo1), (la2, lo2) in zip(ring, ring[1:]):
        if (la1 > lat) != (la2 > lat) and lon < lo1 + (lat - la1) * (lo2 - lo1) / (la2 - la1):
            inside = not inside
    return inside


def locate(text: str) -> tuple[Destination | None, tuple[float, float] | None]:
    """Một điểm đi: (mốc, None) hoặc (None, tọa độ ghim)."""
    pin = PIN.search(text)
    if pin:
        return None, (float(pin[1]), float(pin[2]))
    return places.find(text), None


def picker(target_text: str, dest: Destination) -> list[dict]:
    """Thẻ ảnh nền để bấm chọn nơi đang đứng (hoặc «Vị trí của tôi»); vẽ lỗi thì không có thẻ."""
    try:
        image, bounds = render.basemap()
    except Exception:  # noqa: BLE001 - thẻ chỉ là phần thêm; câu hỏi lại bằng chữ vẫn đủ
        log.exception("wayfinding: could not render the base map")
        return []
    return [{"type": "route_origin_picker", "image_url": f"/v1/wayfinding/image/{image}", **bounds,
             "destination": target_text, "target_label": _title(dest),
             "target_lat": dest.place.point[0], "target_lon": dest.place.point[1]}]


def where(dest: Destination) -> str:
    near = places.nearest_gate(dest.place.point)
    gate = f" Cổng gần nhất là {near[0].name} (khoảng {_metres(near[1])} đường chim bay)." if near else ""
    return f"**{_title(dest)}**{gate}"


def answer(args: str) -> tuple[str, str] | tuple[str, str, list[dict]]:
    """(chữ trả lời, trạng thái[, actions]) cho «/chiduong …», theo thứ tự tham số của ``reply``. Có tuyến thì kèm
    action ``route_map`` (ảnh dẫn đường); chưa biết điểm đi thì kèm ``route_origin_picker``. «lớp tiếp theo» là phòng
    của buổi học sắp tới trong lịch đã lưu trên máy (W5); «giữa các lớp» là các cặp buổi liền nhau không kịp đi bộ
    (``transfers``)."""
    from mcp_servers.services.wayfinding import transfers  # transfers imports this module
    if transfers.PHRASE.search(args):
        return transfers.answer()
    phrase = next_class.PHRASE.search(args)
    if phrase is None:
        return to_place(args)
    progress.report("Đọc lịch học sắp tới (trên máy)")
    found = next_class.find()
    if found is None:
        return ("Mình chưa thấy buổi học nào có ghi phòng trong 7 ngày tới trong lịch đã lưu trên máy (TKB đã nhập, "
                "lịch cá nhân). Bạn ghi thẳng phòng, ví dụ «chỉ đường đến D9-105 từ cổng Parabol».", "needs_information")
    head = f"Lớp tiếp theo: **{found.title}**, {found.when}, phòng {found.room}."
    if not found.known:
        return (f"{head}\n\nMình chưa nhận ra phòng «{found.room}» trong khu Bách khoa nên chưa chỉ đường được. {SCOPE}",
                "needs_information")
    _, origin_text = split(args[:phrase.start()] + " " + args[phrase.end():])
    result = to_place(f"{found.room} từ {origin_text}" if origin_text else found.room)
    return (f"{head}\n\n{result[0]}", *result[1:])


def names_the_timetable(args: str) -> bool:
    """«lớp tiếp theo», «giữa các lớp»: ``answer`` reads the student's saved classes for these, ``to_place`` never."""
    from mcp_servers.services.wayfinding import transfers  # transfers imports this module
    return bool(next_class.PHRASE.search(args) or transfers.PHRASE.search(args))


def to_place(args: str) -> tuple[str, str] | tuple[str, str, list[dict]]:
    """``answer`` for a place named in ``args``, from the map data only."""
    target_text, origin_text = split(args)
    if not target_text:
        return f"Bạn muốn đến tòa hay phòng nào? Cú pháp: {USAGE}.", "needs_information"
    dest = places.find(target_text)
    if dest is None:
        return (f"Mình chưa nhận ra «{target_text}» trong khu Bách khoa. Bạn ghi mã tòa (C1, D3-5, TC, B1…) hoặc mã "
                f"phòng như D3-5-301. {SCOPE} Cú pháp: {USAGE}.", "needs_information")
    pick = "Hoặc bấm vào nơi bạn đang đứng trên bản đồ bên dưới, hay nút «Vị trí của tôi»."
    if not origin_text:
        return (f"{where(dest)}\n\nBạn đang đứng ở đâu? Ghi tên cổng, tòa, mốc hay số nhà gần bạn, ví dụ "
                f"«chỉ đường đến {target_text} từ cổng Parabol». {pick}", "needs_information", picker(target_text, dest))
    origin, pin = locate(origin_text)
    note, start_name, street = "", "", None
    if pin is None:
        address = addresses.parse(origin_text)
        if address is not None:
            found = addresses.locate(address)
            if found is None:
                return (f"{where(dest)}\n\nMình chưa có {address.label} hay số nhà nào gần đó cùng phía phố trong dữ "
                        f"liệu bản đồ (OSM). Bạn ghi một mốc gần đó (cổng, tòa, thư viện) thay cho số nhà. {pick}",
                        "needs_information", picker(target_text, dest))
            origin, pin, note, start_name = None, found.point, found.note, address.label
            street = addresses.on_street(address)
    if origin is None and pin is None:
        if ADDRESS.search(" " + origin_text):
            hint = ("Mình chưa nhận ra tên phố trong địa chỉ này; bạn ghi số nhà kèm tên phố (ví dụ «số 12 Tạ Quang "
                    "Bửu», «5 ngõ 40 Tạ Quang Bửu») hoặc một mốc gần đó.")
        else:
            hint = f"Mình chưa nhận ra «{origin_text}»; bạn ghi tên cổng, mã tòa, số nhà hoặc mốc như thư viện, Hồ Tiền."
        return f"{where(dest)}\n\n{hint} {pick}", "needs_information", picker(target_text, dest)
    if pin is not None and not _in_scope(pin):
        what = start_name[0].upper() + start_name[1:] if start_name else "Điểm bạn ghim"
        return (f"{SCOPE} {what} nằm ngoài phạm vi đó.\n\n[Mở đường đi trong Google Maps]"
                f"({maps_link(pin, dest.place.point)})", "done")
    if origin is not None and origin.place == dest.place:
        return f"Bạn đang ở {dest.place.label} rồi. {arrival(dest)}", "done"

    progress.report(f"Tìm đường đến {dest.place.label}" + (f" (tầng {dest.floor})" if dest.floor else ""))
    world = graph_mod.load()
    if street is None:
        sources = world.snaps_for(origin.place if origin else None, pin)
    else:
        # Nhà có số nhà luôn ở ngoài tường trường (vị trí ước tính có thể rơi qua ranh giới, như dọc ngõ 40).
        sources = [s for s in (world.snap(pin, side=None), world.snap(pin, 60.0, accept=street, side=graph_mod.ANY_SIDE)) if s]
        sources = list({s.edge: s for s in sources}.values())
    targets = world.snaps_for(dest.place)
    route = world.route(sources, targets)
    start_name = origin.place.label if origin else (start_name or "điểm bạn ghim")
    if route is None:
        return (f"Mình chưa tìm được đường đi bộ từ {start_name} tới {dest.place.label} trong dữ liệu bản đồ.\n\n"
                f"[Mở đường đi trong Google Maps]({maps_link(origin.place.point if origin else pin, dest.place.point)})",
                "done")
    if origin and origin.place.kind == "gate_group":
        # «từ cổng Đại Cồ Việt»: tuyến đi từ cổng gần hơn trong nhóm, nói rõ cổng đó.
        start_name = min(places.gates(), key=lambda g: dist_m(g.point, route.start)).label
    minutes = max(1, math.ceil(route.length / WALK_M_PER_MIN))
    link = maps_link(route.start, route.end)
    lines = [f"**Từ {start_name} đến {_title(dest)}**",
             f"Khoảng {_metres(route.length)}, đi bộ khoảng {minutes} phút."]
    if note:
        lines.append(f"Vị trí {start_name}: {note} (dữ liệu OSM), có thể lệch vài chục mét.")
    lines.append("")
    lines += [f"{i}. {line}" for i, line in enumerate(steps(route, dest, origin.place if origin else None), 1)]
    lines += ["", f"[Mở đường đi trong Google Maps]({link})", "", f"_{CREDIT}_"]
    actions = []
    progress.report("Vẽ bản đồ dẫn đường")
    try:
        image = render.render(route, dest, start_name, minutes, _metres(route.length))
    except Exception:  # noqa: BLE001 - ảnh chỉ là phần thêm; lỗi vẽ không được làm hỏng câu trả lời
        log.exception("wayfinding: could not render the route image")
    else:
        actions.append({"type": "route_map", "image_url": f"/v1/wayfinding/image/{image}",
                        "alt": f"Bản đồ đường đi bộ từ {start_name} đến {_title(dest)}",
                        "distance_m": int(round(route.length)), "minutes": minutes, "maps_url": link})
    return "\n".join(lines), "done", actions

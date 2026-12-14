"""Ảnh dẫn đường cho /chiduong (bước W2 của docs/wayfinding_plan.md): PNG vẽ bằng Pillow từ config/wayfinding/.

Không gọi dịch vụ bản đồ nào. Ảnh lưu ở data/wayfinding/out/<id>.png; id là hash của tuyến, nên cùng một tuyến dùng
lại ảnh cũ. Vẽ ở 2× rồi thu nhỏ để nét mịn. Nền sáng trung tính, đọc được ở cả giao diện sáng và tối.
"""
from __future__ import annotations

import hashlib
import json
import math
import os
import re
import tempfile
from functools import lru_cache
from pathlib import Path

from PIL import Image, ImageDraw, ImageFont

from skills.wayfinding.scripts import places
from skills.wayfinding.scripts.graph import Route
from skills.wayfinding.scripts.places import Destination, Place

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / "data" / "wayfinding" / "out"
IMAGE_ID = re.compile(r"^[0-9a-f]{20}$")

WIDTH, HEIGHT = 1200, 900
SCALE = 2  # vẽ ở 2× rồi thu nhỏ
PAD_M = 70.0
MIN_SPAN_M = 320.0
STYLE_VERSION = "7"
KEEP_IMAGES = 200  # ảnh mới nhất được giữ trong data/wayfinding/out (khoảng 60 MB)

COLORS = {
    "bg": "#f3f0e8", "green": "#d9e8cf", "pitch": "#cbe3bf", "water": "#b8d6ec",
    "building": "#dcd5c7", "building_line": "#c4baa7", "campus": "#d5dbe6", "campus_line": "#aeb8ca",
    "target": "#ffd3a1", "target_line": "#e8590c",
    "road": "#ffffff", "road_case": "#d6cdbd", "path": "#cfc4b0",
    "route": "#1c64f2", "route_case": "#ffffff", "walk": "#1c64f2",
    "start": "#1a7f37", "end": "#cf222e", "label": "#3d4451", "label_campus": "#1f3b73",
    "gate": "#b3141f", "ward": "#8250df", "panel": "#ffffff", "panel_line": "#d0d7de", "ink": "#1f2328", "muted": "#57606a",
}
ROAD_WIDTH = {"trunk": 11, "primary": 10, "secondary": 9, "tertiary": 8, "primary_link": 7, "trunk_link": 7,
              "secondary_link": 7, "tertiary_link": 6, "residential": 6, "unclassified": 6, "living_street": 5,
              "service": 4, "pedestrian": 4}
PATHS = {"footway", "path", "steps", "cycleway", "track"}


@lru_cache(maxsize=1)
def _basemap() -> dict:
    return json.loads((places.DATA / "basemap.json").read_text(encoding="utf-8"))


@lru_cache(maxsize=None)
def _font(size: int, bold: bool = False) -> ImageFont.FreeTypeFont | ImageFont.ImageFont:
    names = ("segoeuib.ttf", "arialbd.ttf", "DejaVuSans-Bold.ttf") if bold else ("segoeui.ttf", "arial.ttf", "DejaVuSans.ttf")
    for name in names:
        for folder in (Path("C:/Windows/Fonts"), Path("/usr/share/fonts/truetype/dejavu")):
            path = folder / name
            if path.is_file():
                return ImageFont.truetype(str(path), size * SCALE)
    return ImageFont.load_default(size * SCALE)


def image_id(route: Route, dest: Destination, start_label: str) -> str:
    key = json.dumps([STYLE_VERSION, [p.geom for p in route.pieces], dest.place.osm, dest.room, start_label],
                     ensure_ascii=False)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def path_of(image: str) -> Path | None:
    """File ảnh theo id; None nếu id sai dạng (không cho đi ra ngoài thư mục ảnh)."""
    return OUT / f"{image}.png" if IMAGE_ID.match(image) else None


class _Frame:
    """Khung nhìn: chuyển (lat, lon) sang pixel của ảnh vẽ 2×."""

    def __init__(self, points: list[tuple[float, float]]) -> None:
        lats = [p[0] for p in points]
        lons = [p[1] for p in points]
        mid_lat, mid_lon = (min(lats) + max(lats)) / 2, (min(lons) + max(lons)) / 2
        span_x = (max(lons) - min(lons)) * places.M_LON + 2 * PAD_M
        span_y = (max(lats) - min(lats)) * places.M_LAT + 2 * PAD_M
        span_x = max(span_x, MIN_SPAN_M, span_y * WIDTH / HEIGHT)
        span_y = span_x * HEIGHT / WIDTH
        self.m_per_px = span_x / (WIDTH * SCALE)
        self.lat0, self.lon0 = mid_lat, mid_lon
        self.half_lat = span_y / 2 / places.M_LAT
        self.half_lon = span_x / 2 / places.M_LON

    def px(self, lat: float, lon: float) -> tuple[float, float]:
        x = ((lon - self.lon0) * places.M_LON) / self.m_per_px + WIDTH * SCALE / 2
        y = -((lat - self.lat0) * places.M_LAT) / self.m_per_px + HEIGHT * SCALE / 2
        return (x, y)

    def visible(self, pts: list) -> bool:
        lat_lo, lat_hi = self.lat0 - self.half_lat * 1.2, self.lat0 + self.half_lat * 1.2
        lon_lo, lon_hi = self.lon0 - self.half_lon * 1.2, self.lon0 + self.half_lon * 1.2
        return any(lat_lo <= p[0] <= lat_hi and lon_lo <= p[1] <= lon_hi for p in pts)


class _Labels:
    """Đặt nhãn không đè nhau và không đè lên tuyến: thử nhiều vị trí quanh điểm (sát rồi xa hơn), không còn chỗ
    thì bỏ nhãn đó (với cổng thì bỏ cả chấm, để không có chấm đỏ không tên)."""

    def __init__(self, draw: ImageDraw.ImageDraw) -> None:
        self.draw = draw
        self.boxes: list[tuple[float, float, float, float]] = []

    def block(self, box: tuple[float, float, float, float]) -> None:
        self.boxes.append(box)

    def block_line(self, pts: list[tuple[float, float]], half: float) -> None:
        """Giữ chỗ dọc một đường (pixel 2×): mỗi đoạn chia thành ô vuông cạnh ``2 * half`` liền nhau."""
        for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
            steps = max(1, int(math.hypot(x2 - x1, y2 - y1) // half))
            for i in range(steps + 1):
                x, y = x1 + (x2 - x1) * i / steps, y1 + (y2 - y1) * i / steps
                self.boxes.append((x - half, y - half, x + half, y + half))

    def free(self, box: tuple[float, float, float, float]) -> bool:
        x0, y0, x1, y1 = box
        if x0 < 4 or y0 < 4 or x1 > WIDTH * SCALE - 4 or y1 > HEIGHT * SCALE - 4:
            return False
        m = 3 * SCALE
        return all(x1 + m < a or x0 - m > c or y1 + m < b or y0 - m > d for a, b, c, d in self.boxes)

    def put(self, x: float, y: float, text: str, font, fill: str, gap: float = 0.0, center: bool = True) -> bool:
        w = self.draw.textlength(text, font=font)
        asc, desc = font.getmetrics()
        h = asc + desc
        spots = [(x - w / 2, y - h / 2)] if center else []
        # Đặt xa hơn chỉ cho nhãn cạnh một chấm (cổng): nhãn tòa đặt xa thì dễ đọc nhầm sang tòa bên cạnh.
        for g in (gap + 4 * SCALE,) if center else (gap + 4 * SCALE, gap + 14 * SCALE):
            spots += [(x + g, y - h / 2), (x - g - w, y - h / 2), (x - w / 2, y - g - h), (x - w / 2, y + g),
                      (x + g * 0.7, y - g * 0.7 - h), (x - g * 0.7 - w, y - g * 0.7 - h),
                      (x + g * 0.7, y + g * 0.7), (x - g * 0.7 - w, y + g * 0.7)]
        for ax, ay in spots:
            box = (ax, ay, ax + w, ay + h)
            if self.free(box):
                self.draw.text((ax, ay), text, font=font, fill=fill, stroke_width=3 * SCALE // 2,
                               stroke_fill=COLORS["bg"])
                self.boxes.append(box)
                return True
        return False


def _polygon(draw: ImageDraw.ImageDraw, frame: _Frame, poly: list, fill: str, outline: str | None = None) -> None:
    if len(poly) >= 3 and frame.visible(poly):
        draw.polygon([frame.px(*p) for p in poly], fill=fill, outline=outline)


def _line(draw: ImageDraw.ImageDraw, frame: _Frame, pts: list, fill: str, width: int) -> None:
    if len(pts) >= 2 and frame.visible(pts):
        xy = [frame.px(*p) for p in pts]
        draw.line(xy, fill=fill, width=width * SCALE, joint="curve")
        r = width * SCALE / 2
        for x, y in (xy[0], xy[-1]):
            draw.ellipse((x - r, y - r, x + r, y + r), fill=fill)


def _dashed(draw: ImageDraw.ImageDraw, pts: list[tuple[float, float]], fill: str, width: int, dash: float) -> None:
    for (x1, y1), (x2, y2) in zip(pts, pts[1:]):
        length = math.hypot(x2 - x1, y2 - y1)
        steps = max(1, int(length // dash))
        for i in range(0, steps, 2):
            t0, t1 = i / steps, min(1.0, (i + 1) / steps)
            draw.line((x1 + (x2 - x1) * t0, y1 + (y2 - y1) * t0, x1 + (x2 - x1) * t1, y1 + (y2 - y1) * t1),
                      fill=fill, width=width)


def _pin(draw: ImageDraw.ImageDraw, x: float, y: float, color: str, radius: int) -> None:
    """Chấm đánh dấu: viền trắng, lõi trắng (điểm đi xanh lá, điểm đến đỏ; ô thông tin dùng cùng màu làm chú giải)."""
    r = radius * SCALE
    draw.ellipse((x - r - 2 * SCALE, y - r - 2 * SCALE, x + r + 2 * SCALE, y + r + 2 * SCALE), fill="#8c959f")
    draw.ellipse((x - r, y - r, x + r, y + r), fill=color, outline="white", width=4 * SCALE)
    c = r * 0.35
    draw.ellipse((x - c, y - c, x + c, y + c), fill="white")


def _scale_bar(draw: ImageDraw.ImageDraw, frame: _Frame) -> None:
    metres = next(m for m in (50, 100, 200, 500) if m / frame.m_per_px >= 90 * SCALE)
    length = metres / frame.m_per_px
    x0, y0 = 24 * SCALE, (HEIGHT - 30) * SCALE
    draw.rounded_rectangle((x0 - 10 * SCALE, y0 - 26 * SCALE, x0 + length + 14 * SCALE, y0 + 12 * SCALE),
                           radius=6 * SCALE, fill=COLORS["panel"], outline=COLORS["panel_line"], width=SCALE)
    draw.line((x0, y0, x0 + length, y0), fill=COLORS["ink"], width=3 * SCALE)
    for x in (x0, x0 + length):
        draw.line((x, y0 - 6 * SCALE, x, y0 + 2 * SCALE), fill=COLORS["ink"], width=3 * SCALE)
    draw.text((x0, y0 - 22 * SCALE), f"{metres} m", font=_font(13), fill=COLORS["ink"])
    # Mũi tên Bắc ở góc trên bên phải.
    cx, cy = (WIDTH - 40) * SCALE, 44 * SCALE
    draw.ellipse((cx - 22 * SCALE, cy - 22 * SCALE, cx + 22 * SCALE, cy + 22 * SCALE), fill=COLORS["panel"],
                 outline=COLORS["panel_line"], width=SCALE)
    draw.polygon([(cx, cy - 16 * SCALE), (cx - 8 * SCALE, cy + 6 * SCALE), (cx + 8 * SCALE, cy + 6 * SCALE)],
                 fill=COLORS["ink"])
    draw.text((cx, cy + 13 * SCALE), "B", font=_font(11, bold=True), fill=COLORS["ink"], anchor="mm")


def _panel(draw: ImageDraw.ImageDraw, lines: list[tuple[str, int, bool, str, str | None]]) -> tuple[float, float, float, float]:
    """Ô thông tin góc trên bên trái; dòng có ``dot`` mang chấm màu của ghim tương ứng. Trả về hộp của ô (để nhãn
    tránh)."""
    pad = 14 * SCALE
    dot_w = 18 * SCALE
    widths, heights = [], []
    for text, size, bold, _, dot in lines:
        font = _font(size, bold)
        widths.append(draw.textlength(text, font=font) + (dot_w if dot else 0))
        asc, desc = font.getmetrics()
        heights.append(asc + desc)
    w = max(widths) + 2 * pad
    h = sum(heights) + 2 * pad + 4 * SCALE * (len(lines) - 1)
    x0, y0 = 16 * SCALE, 16 * SCALE
    draw.rounded_rectangle((x0, y0, x0 + w, y0 + h), radius=10 * SCALE, fill=COLORS["panel"],
                           outline=COLORS["panel_line"], width=SCALE)
    y = y0 + pad
    for (text, size, bold, color, dot), lh in zip(lines, heights):
        x = x0 + pad
        if dot:
            r = 6 * SCALE
            cy = y + lh / 2 + SCALE
            draw.ellipse((x, cy - r, x + 2 * r, cy + r), fill=dot, outline="white", width=SCALE)
            x += dot_w
        draw.text((x, y), text, font=_font(size, bold), fill=color)
        y += lh + 4 * SCALE
    return (x0, y0, x0 + w, y0 + h)


def render(route: Route, dest: Destination, start_label: str, minutes: int, length_text: str) -> str:
    """Vẽ ảnh của tuyến (nếu chưa có) và trả về id ảnh."""
    image = image_id(route, dest, start_label)
    target = OUT / f"{image}.png"
    if target.is_file():
        _touch(target)
        return image
    pts = [p for piece in route.pieces for p in piece.geom] + list(dest.place.outline)
    frame = _Frame(pts)
    canvas = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), COLORS["bg"])
    draw = ImageDraw.Draw(canvas)
    _draw_base(draw, frame, dest.place)

    # Tuyến: viền trắng, nét xanh; đoạn đi bộ ngoài đường (từ điểm tới lối gần nhất) nét đứt.
    for piece in route.pieces:
        if piece.hw != "walk":
            _line(draw, frame, list(piece.geom), COLORS["route_case"], 13)
    for piece in route.pieces:
        if piece.hw != "walk":
            _line(draw, frame, list(piece.geom), COLORS["route"], 8)
        else:
            _dashed(draw, [frame.px(*p) for p in piece.geom], COLORS["walk"], 5 * SCALE, 9 * SCALE)

    labels = _Labels(draw)
    floor = f"Tầng {dest.floor} · phòng {dest.room}" if dest.room and dest.floor else (
        f"Phòng {dest.room}" if dest.room else "")
    lines = [(f"Đến {dest.place.label}", 22, True, COLORS["ink"], COLORS["end"])]
    if floor:
        lines.append((floor, 18, True, COLORS["target_line"], None))
    lines.append((f"{length_text} · khoảng {minutes} phút đi bộ", 15, False, COLORS["muted"], None))
    lines.append((f"Từ {start_label}", 15, False, COLORS["muted"], COLORS["start"]))
    labels.block(_panel(draw, lines))

    # Chỗ của hai ghim được giữ trước, nhưng ghim vẽ sau cùng (không bị chấm cổng hay nhãn đè lên).
    sx, sy = frame.px(*route.start)
    ex, ey = frame.px(*route.end)
    for x, y in ((sx, sy), (ex, ey)):
        labels.block((x - 18 * SCALE, y - 18 * SCALE, x + 18 * SCALE, y + 18 * SCALE))
    for piece in route.pieces:
        labels.block_line([frame.px(*q) for q in piece.geom], 7 * SCALE)
    _furniture(draw, frame, labels)
    _place_labels(draw, frame, labels, dest.place)
    _pin(draw, sx, sy, COLORS["start"], 11)
    _pin(draw, ex, ey, COLORS["end"], 14)
    _save(canvas, target)
    return image


def _touch(target: Path) -> None:
    """Một ảnh vừa được dùng lại: đặt lại giờ sửa để ``prune`` (xếp theo giờ sửa) xóa ảnh lâu không dùng trước."""
    try:
        os.utime(target, None)
    except OSError:
        pass


def _save(canvas: Image.Image, target: Path) -> None:
    out = canvas.resize((WIDTH, HEIGHT), Image.LANCZOS)
    OUT.mkdir(parents=True, exist_ok=True)
    # Tên tạm riêng cho mỗi lần lưu: hai luồng vẽ cùng một tuyến không ghi chung một tệp (trước đây chỉ theo PID).
    handle, name = tempfile.mkstemp(prefix=f"{target.stem}.", suffix=".tmp", dir=OUT)
    os.close(handle)
    tmp = Path(name)
    try:
        out.save(tmp, "PNG", optimize=True)
        os.replace(tmp, target)
    finally:
        tmp.unlink(missing_ok=True)
    prune()


def prune(keep: int | None = None) -> int:
    """Giữ ``KEEP_IMAGES`` ảnh dùng gần nhất trong thư mục ảnh (giờ sửa, đặt lại mỗi lần dùng lại: ``_touch``), xóa ảnh
    lâu không dùng hơn (mỗi ảnh khoảng 300 KB); trả về số ảnh đã xóa. Thẻ cũ trong lịch sử chat mà ảnh đã bị xóa thì báo
    «Không tải được ảnh», chỉ dẫn bằng chữ vẫn còn. Ảnh nền để ghim (``basemap_id``) không bao giờ bị xóa."""
    keep = KEEP_IMAGES if keep is None else keep
    try:
        base = basemap_id()
    except Exception:  # không đọc được ranh giới phường: không có ảnh nền nào để giữ
        base = None
    try:
        files = sorted((f for f in OUT.glob("*.png") if IMAGE_ID.match(f.stem) and f.stem != base),
                       key=lambda f: f.stat().st_mtime, reverse=True)
    except OSError:
        return 0
    removed = 0
    for old in files[keep:]:
        try:
            old.unlink()
            removed += 1
        except OSError:  # đang được đọc hay đã bị xóa: để lần sau
            pass
    return removed


def _draw_base(draw: ImageDraw.ImageDraw, frame: _Frame, target: Place | None) -> None:
    """Nền: cây xanh, sân, mặt nước, tòa (tòa của trường màu xanh xám, tòa đích màu cam), đường."""
    base = _basemap()
    for item in base["green"]:
        _polygon(draw, frame, item["poly"], COLORS["green"])
    for item in base["pitches"]:
        _polygon(draw, frame, item["poly"], COLORS["pitch"])
    for item in base["water"]:
        _polygon(draw, frame, item["poly"], COLORS["water"])
    campus_ids = {p.osm for p in places.load() if p.campus}
    for item in base["buildings"]:
        if target is not None and item["id"] == target.osm:
            continue
        campus = item["id"] in campus_ids
        _polygon(draw, frame, item["poly"], COLORS["campus" if campus else "building"],
                 COLORS["campus_line" if campus else "building_line"])
    if target is not None and target.outline:
        _polygon(draw, frame, list(target.outline), COLORS["target"], COLORS["target_line"])
    roads = [r for r in base["roads"] if frame.visible(r["line"])]
    for road in roads:
        if road["hw"] in PATHS:
            _line(draw, frame, road["line"], COLORS["path"], 2)
    for road in sorted((r for r in roads if r["hw"] not in PATHS), key=lambda r: ROAD_WIDTH.get(r["hw"], 4)):
        _line(draw, frame, road["line"], COLORS["road_case"], ROAD_WIDTH.get(road["hw"], 4) + 2)
    for road in sorted((r for r in roads if r["hw"] not in PATHS), key=lambda r: ROAD_WIDTH.get(r["hw"], 4)):
        _line(draw, frame, road["line"], COLORS["road"], ROAD_WIDTH.get(road["hw"], 4))


def _furniture(draw: ImageDraw.ImageDraw, frame: _Frame, labels: _Labels) -> None:
    """Ghi công OSM, thước tỉ lệ, mũi tên Bắc; giữ chỗ để nhãn không đè lên."""
    labels.block(((WIDTH - 70) * SCALE, 14 * SCALE, (WIDTH - 10) * SCALE, 80 * SCALE))
    labels.block((0, (HEIGHT - 64) * SCALE, 200 * SCALE, HEIGHT * SCALE))
    credit = "© OpenStreetMap contributors"
    font = _font(12)
    w = draw.textlength(credit, font=font)
    cx, cy = WIDTH * SCALE - w - 12 * SCALE, (HEIGHT - 24) * SCALE
    draw.rectangle((cx - 6 * SCALE, cy - 3 * SCALE, WIDTH * SCALE, HEIGHT * SCALE), fill=COLORS["panel"])
    draw.text((cx, cy), credit, font=font, fill=COLORS["muted"])
    labels.block((cx - 6 * SCALE, cy - 3 * SCALE, WIDTH * SCALE, HEIGHT * SCALE))
    _scale_bar(draw, frame)


def _place_labels(draw: ImageDraw.ImageDraw, frame: _Frame, labels: _Labels, target: Place | None,
                  others: bool = True) -> None:
    """Nhãn tòa và cổng trong khung: cổng, tòa của trường, rồi (nếu ``others``) tòa khác có mã."""
    shown: list[tuple[int, Place]] = []
    for place in places.load():
        if (target is not None and place.osm == target.osm) or not frame.visible([place.point]):
            continue
        if place.kind == "gate":
            shown.append((0, place))
        elif place.kind == "building" and place.campus:
            shown.append((1 if place.code else 2, place))
        elif place.kind == "building" and place.code and others:
            shown.append((3, place))
    def inside(x: float, y: float) -> bool:  # frame.visible có lề 20%: mốc ở ngoài khung thì không ghi nhãn trôi ra mép
        return 12 * SCALE <= x <= (WIDTH - 12) * SCALE and 12 * SCALE <= y <= (HEIGHT - 12) * SCALE

    # Giữ chỗ mọi chấm cổng trước, để nhãn của cổng này không đè lên chấm của cổng bên cạnh (hai cổng Đại Cồ Việt).
    dot = 6 * SCALE
    for rank, place in shown:
        x, y = frame.px(*place.point)
        if rank == 0 and inside(x, y):
            labels.block((x - dot, y - dot, x + dot, y + dot))
    for rank, place in sorted(shown, key=lambda item: (item[0], len(item[1].name))):
        x, y = frame.px(*place.point)
        if not inside(x, y):
            continue
        if rank == 0:
            r = 6 * SCALE
            if labels.put(x, y, place.name, _font(13), COLORS["gate"], gap=r, center=False):
                draw.ellipse((x - r, y - r, x + r, y + r), fill=COLORS["gate"], outline="white", width=2 * SCALE)
        else:
            text = place.code if place.code and rank < 3 else (place.code or place.name)
            if rank == 2 and len(text) > 28:
                continue
            labels.put(x, y, text, _font(14 if rank == 1 else 12, bold=rank == 1),
                       COLORS["label_campus"] if rank < 3 else COLORS["label"])


# ---- ảnh nền để ghim điểm đi (W3) -------------------------------------------------------------------------------

def basemap_id() -> str:
    """Id ảnh nền cả phường: đổi khi kiểu vẽ hoặc ranh giới đổi. ``prune`` không bao giờ xóa ảnh này."""
    key = json.dumps([STYLE_VERSION, "basemap", places.ward_rings()], ensure_ascii=False)
    return hashlib.sha256(key.encode("utf-8")).hexdigest()[:20]


def basemap() -> tuple[str, dict[str, float]]:
    """Ảnh nền cả phường (không có tuyến) để sinh viên bấm chọn nơi đang đứng, và khung tọa độ của ảnh.

    Ảnh chiếu thẳng (lat, lon) → pixel tuyến tính, nên trang web đổi điểm bấm ra tọa độ chỉ bằng ``bounds``.
    """
    rings = places.ward_rings()
    frame = _Frame([p for ring in rings for p in ring])
    bounds = {"south": frame.lat0 - frame.half_lat, "north": frame.lat0 + frame.half_lat,
              "west": frame.lon0 - frame.half_lon, "east": frame.lon0 + frame.half_lon}
    image = basemap_id()
    target = OUT / f"{image}.png"
    if target.is_file():
        _touch(target)
        return image, bounds
    canvas = Image.new("RGB", (WIDTH * SCALE, HEIGHT * SCALE), COLORS["bg"])
    draw = ImageDraw.Draw(canvas)
    _draw_base(draw, frame, None)
    for ring in rings:
        _dashed(draw, [frame.px(*p) for p in ring], COLORS["ward"], 3 * SCALE, 8 * SCALE)
    labels = _Labels(draw)
    labels.block(_panel(draw, [("Bấm vào nơi bạn đang đứng", 18, True, COLORS["ink"], COLORS["start"]),
                               ("Đường nét đứt: phường Bách Khoa (ranh giới cũ)", 14, False, COLORS["muted"], None)]))
    _furniture(draw, frame, labels)
    _place_labels(draw, frame, labels, None, others=False)
    _save(canvas, target)
    return image, bounds

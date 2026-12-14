r"""Vẽ ảnh xem trước để chủ dự án duyệt dữ liệu Chỉ đường (không phải ảnh skill trả cho sinh viên).

    .\.venv\Scripts\python.exe -X utf8 scripts/wayfinding_preview.py <out.png> ["Tên A|Tên B" ...]

Vẽ nền, ranh giới phường cũ (tím), mã các tòa (xanh: thuộc trường), lối vào (ô xanh lá), cổng (chấm đỏ) và,
nếu có, tuyến ngắn nhất giữa từng cặp mốc (theo tên trong config/wayfinding/places.yaml; nối vào nút gần nhất).
"""
import json, sys, heapq, yaml
from PIL import Image, ImageDraw, ImageFont
sys.path.insert(0, str(__import__("pathlib").Path(__file__).resolve().parent))
import wayfinding_build as wb
out = sys.argv[1]; route_pairs = [tuple(x.split("|")) for x in sys.argv[2:]]
bm = json.load(open("config/wayfinding/basemap.json", encoding="utf8"))
g = json.load(open("config/wayfinding/graph.json", encoding="utf8"))
places = yaml.safe_load(open("config/wayfinding/places.yaml", encoding="utf8"))["places"]
ring = bm["ward"][0]
lats = [p[0] for p in ring]; lons = [p[1] for p in ring]
S_, N_, W_, E_ = min(lats) - 0.0006, max(lats) + 0.0006, min(lons) - 0.0006, max(lons) + 0.0006
W = 2000; mx = wb.M_LON * (E_ - W_); my = wb.M_LAT * (N_ - S_); H = int(W * my / mx)
def P(lat, lon): return ((lon - W_) / (E_ - W_) * W, (N_ - lat) / (N_ - S_) * H)
im = Image.new("RGB", (W, H), "#f6f4ef"); d = ImageDraw.Draw(im)
font = ImageFont.truetype("C:/Windows/Fonts/segoeui.ttf", 15); fb = ImageFont.truetype("C:/Windows/Fonts/segoeuib.ttf", 17)
for k, col in (("green", "#dcebd2"), ("pitches", "#cfe5c4"), ("water", "#bcd8ee")):
    for x in bm[k]:
        if len(x["poly"]) > 2: d.polygon([P(*p) for p in x["poly"]], fill=col)
for b in bm["buildings"]: d.polygon([P(*p) for p in b["poly"]], fill="#d9d3c7", outline="#bdb5a6")
widths = {"trunk": 9, "primary": 8, "secondary": 7, "tertiary": 6, "residential": 4, "service": 3, "footway": 2, "pedestrian": 3, "steps": 2, "path": 2}
for r in sorted(bm["roads"], key=lambda r: widths.get(r["hw"], 2)):
    col = "#ffffff" if r["hw"] not in ("footway", "path", "steps", "cycleway") else "#e08a6b"
    d.line([P(*p) for p in r["line"]], fill=col, width=widths.get(r["hw"], 2))
d.line([P(*p) for p in ring], fill="#7a5ab8", width=3)
adj = {}
for e in g["edges"]:
    adj.setdefault(str(e["a"]), []).append((str(e["b"]), e))
    adj.setdefault(str(e["b"]), []).append((str(e["a"]), e))
nodes = g["nodes"]
def nearest(pt): return min((wb.dist_m(pt, (v["lat"], v["lon"])), n) for n, v in nodes.items() if n in adj)[1]
by = {p["name"]: p for p in places}
for a, b in route_pairs:
    s, t = nearest((by[a]["lat"], by[a]["lon"])), nearest((by[b]["lat"], by[b]["lon"]))
    dist = {s: 0}; prev = {}; pq = [(0, s)]
    while pq:
        dd, u = heapq.heappop(pq)
        if u == t: break
        if dd > dist[u]: continue
        for v, e in adj[u]:
            if dd + e["len"] < dist.get(v, 1e18): dist[v] = dd + e["len"]; prev[v] = (u, e); heapq.heappush(pq, (dist[v], v))
    u = t
    while u != s:
        pu, e = prev[u]; d.line([P(*p) for p in e["geom"]], fill="#1f6feb", width=6); u = pu
for p in places:
    if p.get("hidden"): continue
    x, y = P(p["lat"], p["lon"])
    if p["kind"] == "gate":
        d.ellipse((x-7, y-7, x+7, y+7), fill="#d1242f"); d.text((x+9, y-10), p["name"], fill="#d1242f", font=font)
    elif p["campus"] or p["code"]:
        col = "#0b3d91" if p["campus"] else "#666"
        label = p["code"] or p["name"]
        d.text((x, y), label, fill=col, font=fb if p["campus"] else font, anchor="mm")
        for en in p["entrances"]:
            ex, ey = P(en["lat"], en["lon"]); d.rectangle((ex-3, ey-3, ex+3, ey+3), fill="#2da44e")
d.text((10, H - 24), "© OpenStreetMap contributors · bản xem trước để duyệt (không phải ảnh của skill)", fill="#333", font=font)
im.save(out); print(out, im.size)

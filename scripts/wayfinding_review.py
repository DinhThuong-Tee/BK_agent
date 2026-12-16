r"""Trang duyệt 57 mốc của trường cho skill Chỉ đường, và áp kết quả duyệt vào config/wayfinding/places.yaml.

    .\.venv\Scripts\python.exe -X utf8 scripts/wayfinding_review.py page              # → data/wayfinding/review/index.html
    .\.venv\Scripts\python.exe -X utf8 scripts/wayfinding_review.py apply <file.json>  # áp kết quả, in thay đổi
    .\.venv\Scripts\python.exe -X utf8 scripts/wayfinding_review.py apply <file.json> --dry-run

Trang là một file HTML tự chứa (ảnh nhúng sẵn), mở bằng trình duyệt, không gọi mạng ngoài link «Xem trên Google Maps» mà
chủ dự án tự bấm để đối chiếu bằng mắt. Không chép tọa độ hay tên từ Google: điều khoản Google Maps không cho đưa nội dung
của họ vào bộ bản đồ khác; vị trí lối vào đặt bằng cách bấm lên ảnh bản đồ OSM của app (docs/wayfinding_plan.md).
"""
from __future__ import annotations

import argparse
import base64
import io
import json
import sys
from datetime import datetime
from pathlib import Path

import yaml
from PIL import Image, ImageDraw

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp_servers.services.wayfinding import places, render  # noqa: E402

PLACES = ROOT / "config" / "wayfinding" / "places.yaml"
OUT = ROOT / "data" / "wayfinding" / "review" / "index.html"
IMAGE_W, IMAGE_H = 900, 675
HEADER_KEYS = "# Sửa tay được"


def reviewable() -> list[places.Place]:
    """Mốc của trường cần duyệt: mọi mốc ``campus`` trừ mục chung của một nhóm cổng."""
    return [p for p in places.load() if p.campus and p.kind != "gate_group"]


def crop(place: places.Place) -> tuple[str, dict[str, float]]:
    """Ảnh bản đồ quanh một mốc (mốc tô cam, nhãn các tòa và cổng xung quanh) dạng JPEG base64, và khung tọa độ."""
    frame = render._Frame(list(place.outline) or [place.point])
    canvas = Image.new("RGB", (render.WIDTH * render.SCALE, render.HEIGHT * render.SCALE), render.COLORS["bg"])
    draw = ImageDraw.Draw(canvas)
    render._draw_base(draw, frame, place)
    labels = render._Labels(draw)
    x, y = frame.px(*place.point)
    labels.block((x - 40 * render.SCALE, y - 20 * render.SCALE, x + 40 * render.SCALE, y + 20 * render.SCALE))
    render._furniture(draw, frame, labels)
    render._place_labels(draw, frame, labels, place)
    image = canvas.resize((IMAGE_W, IMAGE_H), Image.LANCZOS)
    buffer = io.BytesIO()
    image.save(buffer, "JPEG", quality=82, optimize=True)
    bounds = {"south": frame.lat0 - frame.half_lat, "north": frame.lat0 + frame.half_lat,
              "west": frame.lon0 - frame.half_lon, "east": frame.lon0 + frame.half_lon}
    return base64.b64encode(buffer.getvalue()).decode("ascii"), bounds


def page() -> Path:
    raw = {str(item["osm"]): item for item in yaml.safe_load(PLACES.read_text(encoding="utf-8"))["places"]}
    items = []
    for place in sorted(reviewable(), key=lambda p: (p.kind != "building", p.code or "~", p.name)):
        image, bounds = crop(place)
        source = raw[place.osm]
        items.append({
            "osm": place.osm, "name": place.name, "code": place.code or "", "kind": place.kind,
            "aliases": list(place.aliases), "levels": place.levels, "units": list(place.units),
            "lat": place.point[0], "lon": place.point[1], "reviewed": bool(source.get("reviewed")),
            "note": str(source.get("note") or ""),
            "entrances": [{"lat": e[0], "lon": e[1], "src": "osm"} for e in place.entrances],
            "image": image, **bounds,
        })
        print(f"  {place.code or place.name}", flush=True)
    html = TEMPLATE.replace("__DATA__", json.dumps(items, ensure_ascii=False).replace("</", "<\\/"))
    html = html.replace("__COUNT__", str(len(items))).replace("__DATE__", datetime.now().strftime("%d/%m/%Y %H:%M"))
    OUT.parent.mkdir(parents=True, exist_ok=True)
    OUT.write_text(html, encoding="utf-8")
    return OUT


# ---- áp kết quả -------------------------------------------------------------------------------------------------

def _aliases(value) -> list[str]:
    if isinstance(value, str):
        value = value.split(",")
    seen, out = set(), []
    for alias in value or []:
        alias = " ".join(str(alias).split())
        if alias and alias.casefold() not in seen:
            seen.add(alias.casefold())
            out.append(alias)
    return out


def apply(path: Path, dry_run: bool = False) -> list[str]:
    """Áp file JSON trang duyệt xuất ra; trả về danh sách thay đổi (một dòng mỗi thay đổi)."""
    result = json.loads(path.read_text(encoding="utf-8"))
    text = PLACES.read_text(encoding="utf-8")
    header = "".join(line + "\n" for line in text.splitlines() if line.startswith("#"))
    data = yaml.safe_load(text)
    by_osm = {str(item["osm"]): item for item in data["places"]}
    changes: list[str] = []
    for row in result.get("items", []):
        item = by_osm.get(str(row.get("osm")))
        if item is None:
            changes.append(f"BỎ QUA {row.get('osm')}: không có trong places.yaml")
            continue
        label = item.get("code") or item["name"]
        if row.get("status") not in {"ok", "fix"}:
            continue
        name = " ".join(str(row.get("name") or "").split())
        if name and name != item["name"]:
            changes.append(f"{label}: tên «{item['name']}» → «{name}»")
            item["name"] = name
        code = " ".join(str(row.get("code") or "").split()) or None
        if code != item.get("code"):
            changes.append(f"{label}: mã {item.get('code')} → {code}")
            item["code"] = code
        aliases = _aliases(row.get("aliases"))
        if aliases != list(item.get("aliases") or []):
            changes.append(f"{label}: tên gọi khác {item.get('aliases') or []} → {aliases}")
            item["aliases"] = aliases
        levels = row.get("levels")
        levels = int(levels) if str(levels or "").strip().isdigit() else None
        if levels != item.get("levels"):
            changes.append(f"{label}: số tầng {item.get('levels')} → {levels}")
            item["levels"] = levels
        note = " ".join(str(row.get("note") or "").split())
        if note and note != (item.get("note") or ""):
            changes.append(f"{label}: ghi chú → «{note}»")
            item["note"] = note
        if row.get("entrances_changed"):
            entrances = [{"lat": round(float(e["lat"]), 6), "lon": round(float(e["lon"]), 6), "kind": "manual"}
                         for e in row.get("entrances") or []]
            changes.append(f"{label}: lối vào {len(item.get('entrances') or [])} → {len(entrances)} (đặt ở trang duyệt)")
            item["entrances"] = entrances
            item["entrances_manual"] = True
        if not item.get("reviewed"):
            changes.append(f"{label}: đã duyệt")
            item["reviewed"] = True
    if not dry_run and changes:
        write(header, data)
    return changes


def write(header: str, data: dict) -> None:
    """Ghi places.yaml như scripts/wayfinding_build.py (cùng cách dump), giữ kiểu xuống dòng của file đang có."""
    body = header + yaml.safe_dump(data, allow_unicode=True, sort_keys=False, width=120)
    crlf = b"\r\n" in PLACES.read_bytes()
    PLACES.write_bytes((body.replace("\n", "\r\n") if crlf else body).encode("utf-8"))


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("page")
    run = sub.add_parser("apply")
    run.add_argument("file", type=Path)
    run.add_argument("--dry-run", action="store_true")
    args = parser.parse_args()
    if args.command == "page":
        print(f"wrote {page()}")
        return 0
    changes = apply(args.file, args.dry_run)
    print("\n".join(changes) or "không có thay đổi")
    print(("(chạy thử, chưa ghi)" if args.dry_run else f"đã ghi {PLACES}") if changes else "")
    return 0


TEMPLATE = r"""<!doctype html>
<html lang="vi">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Duyệt mốc Chỉ đường</title>
<style>
:root { --bg:#f6f7f9; --card:#fff; --ink:#1f2328; --muted:#57606a; --line:#d0d7de; --ok:#1a7f37; --fix:#bc4c00;
        --accent:#0969da; --osm:#0969da; --new:#1a7f37; }
@media (prefers-color-scheme: dark) {
  :root { --bg:#0d1117; --card:#161b22; --ink:#e6edf3; --muted:#8d96a0; --line:#30363d; --ok:#3fb950; --fix:#f0883e;
          --accent:#4493f8; }
}
* { box-sizing:border-box; }
body { margin:0; background:var(--bg); color:var(--ink); font:15px/1.5 "Segoe UI", system-ui, sans-serif; }
header { position:sticky; top:0; z-index:5; background:var(--card); border-bottom:1px solid var(--line); padding:10px 16px;
         display:flex; flex-wrap:wrap; gap:10px 16px; align-items:center; }
header h1 { font-size:18px; margin:0; }
header .grow { flex:1; }
main { max-width:1500px; margin:0 auto; padding:16px; }
.help { color:var(--muted); margin:0 0 16px; max-width:1100px; }
.card { background:var(--card); border:1px solid var(--line); border-left:6px solid var(--line); border-radius:10px;
        margin:0 0 16px; display:grid; grid-template-columns:minmax(0, 900px) minmax(280px, 1fr); overflow:hidden; }
.card.ok { border-left-color:var(--ok); } .card.fix { border-left-color:var(--fix); }
@media (max-width: 900px) { .card { grid-template-columns:1fr; } }
.map { position:relative; cursor:crosshair; line-height:0; }
.map img { width:100%; height:auto; display:block; user-select:none; }
.dot { position:absolute; width:16px; height:16px; margin:-8px 0 0 -8px; border:2px solid #fff; border-radius:3px;
       box-shadow:0 0 0 1px rgba(0,0,0,.45); cursor:pointer; }
.dot.osm { background:var(--osm); } .dot.new { background:var(--new); border-radius:50%; }
.dot.point { background:#cf222e; border-radius:50%; width:12px; height:12px; margin:-6px 0 0 -6px; cursor:default; }
.side { padding:14px 16px; display:flex; flex-direction:column; gap:8px; }
.side h2 { margin:0; font-size:20px; } .meta { color:var(--muted); font-size:13px; margin:0; }
label { display:flex; flex-direction:column; gap:2px; font-size:13px; color:var(--muted); }
input, textarea, select { font:inherit; color:var(--ink); background:var(--bg); border:1px solid var(--line); border-radius:6px;
        padding:5px 8px; }
textarea { min-height:52px; resize:vertical; }
.row { display:flex; flex-wrap:wrap; gap:8px; align-items:center; }
button { font:inherit; padding:6px 12px; border-radius:6px; border:1px solid var(--line); background:var(--card);
         color:var(--ink); cursor:pointer; }
button.on-ok { background:var(--ok); color:#fff; border-color:var(--ok); }
button.on-fix { background:var(--fix); color:#fff; border-color:var(--fix); }
button.primary { background:var(--accent); color:#fff; border-color:var(--accent); }
a { color:var(--accent); }
.legend span { display:inline-flex; align-items:center; gap:6px; margin-right:14px; }
.legend i { display:inline-block; width:12px; height:12px; border:2px solid #fff; box-shadow:0 0 0 1px rgba(0,0,0,.45); }
.hidden { display:none; }
</style>
</head>
<body>
<header>
  <h1>Duyệt mốc Chỉ đường</h1>
  <span id="progress"></span>
  <span class="grow"></span>
  <label style="flex-direction:row;align-items:center;gap:6px">Hiện
    <select id="filter"><option value="all">tất cả</option><option value="todo">chưa duyệt</option>
      <option value="fix">cần sửa</option><option value="ok">đúng</option></select></label>
  <button class="primary" id="export">Tải kết quả (JSON)</button>
</header>
<main>
<p class="help">__COUNT__ mốc của trường, dựng ngày __DATE__ từ OpenStreetMap. Với mỗi mốc: mở «Xem trên Google Maps» để đối
chiếu bằng mắt (chỉ nhìn, không chép tọa độ), sửa tên/mã/tên gọi khác nếu cần, rồi bấm <b>Đúng</b> hoặc <b>Cần sửa</b>
(sửa xong). <b>Bấm lên ảnh</b> để thêm lối vào (cửa sinh viên hay đi); bấm vào một lối vào để xóa nó. Mọi thứ tự lưu trong
trình duyệt này; xong thì bấm «Tải kết quả (JSON)» và gửi file đó để áp vào app.</p>
<p class="help legend"><span><i style="background:#cf222e;border-radius:50%"></i>vị trí mốc</span>
<span><i style="background:var(--osm)"></i>lối vào có trong OSM</span>
<span><i style="background:var(--new);border-radius:50%"></i>lối vào bạn thêm</span>
<span>Tòa đang duyệt tô cam.</span></p>
<div id="cards"></div>
</main>
<script>
const DATA = __DATA__;
const KEY = "bk-wayfinding-review-v1";
let saved = {};
try { saved = JSON.parse(localStorage.getItem(KEY) || "{}") || {}; } catch (e) { saved = {}; }
const state = {};
for (const item of DATA) {
  const s = saved[item.osm] || {};
  state[item.osm] = {
    status: s.status ?? (item.reviewed ? "ok" : null),
    name: s.name ?? item.name, code: s.code ?? item.code, aliases: s.aliases ?? item.aliases.join(", "),
    levels: s.levels ?? (item.levels ?? ""), note: s.note ?? "",
    entrances: s.entrances ?? item.entrances.map(e => ({...e})), entrances_changed: s.entrances_changed ?? false,
  };
}
function save() { try { localStorage.setItem(KEY, JSON.stringify(state)); } catch (e) {} progress(); }
function progress() {
  const done = DATA.filter(i => state[i.osm].status).length;
  const fix = DATA.filter(i => state[i.osm].status === "fix").length;
  document.getElementById("progress").textContent = `Đã duyệt ${done}/${DATA.length}` + (fix ? ` · ${fix} cần sửa` : "");
}
function el(tag, attrs = {}, ...kids) {
  const node = document.createElement(tag);
  for (const [k, v] of Object.entries(attrs)) {
    if (k === "class") node.className = v; else if (k.startsWith("on")) node.addEventListener(k.slice(2), v);
    else node.setAttribute(k, v);
  }
  for (const kid of kids) node.append(kid);
  return node;
}
function pos(item, lat, lon) {
  return { left: ((lon - item.west) / (item.east - item.west) * 100) + "%",
           top: ((item.north - lat) / (item.north - item.south) * 100) + "%" };
}
function card(item) {
  const st = state[item.osm];
  const box = el("section", { class: "card", id: "c-" + item.osm });
  const map = el("div", { class: "map", title: "Bấm để thêm lối vào" });
  const img = el("img", { src: "data:image/jpeg;base64," + item.image, alt: "Bản đồ quanh " + item.name, draggable: "false" });
  map.append(img);
  const dots = el("div");
  map.append(dots);
  function drawDots() {
    dots.replaceChildren();
    const p = el("span", { class: "dot point", title: "Vị trí mốc" });
    Object.assign(p.style, pos(item, item.lat, item.lon));
    dots.append(p);
    st.entrances.forEach((e, i) => {
      const d = el("span", { class: "dot " + (e.src === "osm" ? "osm" : "new"),
                             title: (e.src === "osm" ? "Lối vào OSM" : "Lối vào bạn thêm") + " — bấm để xóa" });
      Object.assign(d.style, pos(item, e.lat, e.lon));
      d.addEventListener("click", ev => { ev.stopPropagation(); st.entrances.splice(i, 1); st.entrances_changed = true;
                                           drawDots(); save(); });
      dots.append(d);
    });
  }
  map.addEventListener("click", ev => {
    const r = img.getBoundingClientRect();
    const fx = (ev.clientX - r.left) / r.width, fy = (ev.clientY - r.top) / r.height;
    st.entrances.push({ lat: item.north - fy * (item.north - item.south), lon: item.west + fx * (item.east - item.west), src: "new" });
    st.entrances_changed = true; drawDots(); save();
  });
  drawDots();

  const field = (labelText, key, tag = "input") => {
    const input = el(tag, {});
    input.value = st[key];
    input.addEventListener("input", () => { st[key] = input.value; save(); });
    return el("label", {}, labelText, input);
  };
  const ok = el("button", { type: "button" }, "Đúng");
  const fix = el("button", { type: "button" }, "Cần sửa (đã sửa)");
  const clear = el("button", { type: "button" }, "Bỏ duyệt");
  function paint() {
    box.classList.toggle("ok", st.status === "ok"); box.classList.toggle("fix", st.status === "fix");
    ok.className = st.status === "ok" ? "on-ok" : ""; fix.className = st.status === "fix" ? "on-fix" : "";
    applyFilter();
  }
  ok.addEventListener("click", () => { st.status = "ok"; paint(); save(); });
  fix.addEventListener("click", () => { st.status = "fix"; paint(); save(); });
  clear.addEventListener("click", () => { st.status = null; paint(); save(); });
  const resetEntrances = el("button", { type: "button" }, "Khôi phục lối vào OSM");
  resetEntrances.addEventListener("click", () => { st.entrances = item.entrances.map(e => ({...e})); st.entrances_changed = false;
                                                   drawDots(); save(); });
  const gmaps = `https://www.google.com/maps/search/?api=1&query=${item.lat.toFixed(6)},${item.lon.toFixed(6)}`;
  const kind = { building: "tòa nhà", gate: "cổng", landmark: "mốc" }[item.kind] || item.kind;
  const side = el("div", { class: "side" },
    el("h2", {}, (item.code ? item.code + " · " : "") + item.name),
    el("p", { class: "meta" }, `${kind} · OSM ${item.osm} · ${item.entrances.length} lối vào trong OSM`
       + (item.units.length ? " · đơn vị trong tòa: " + item.units.join(", ") : "")),
    el("p", {}, el("a", { href: gmaps, target: "_blank", rel: "noopener noreferrer" }, "Xem chỗ này trên Google Maps ↗")),
    field("Tên", "name"), field("Mã tòa (để trống nếu không có)", "code"),
    field("Tên gọi khác (cách nhau bằng dấu phẩy)", "aliases"), field("Số tầng", "levels"),
    field("Ghi chú (sai gì, đã sửa gì)", "note", "textarea"),
    el("div", { class: "row" }, ok, fix, clear),
    el("div", { class: "row" }, resetEntrances),
    item.note ? el("p", { class: "meta" }, "Ghi chú hiện có: " + item.note) : "");
  box.append(map, side);
  box._paint = paint;
  return box;
}
function applyFilter() {
  const f = document.getElementById("filter").value;
  for (const item of DATA) {
    const s = state[item.osm].status;
    const show = f === "all" || (f === "todo" && !s) || f === s;
    document.getElementById("c-" + item.osm)?.classList.toggle("hidden", !show);
  }
}
const cards = document.getElementById("cards");
for (const item of DATA) { const c = card(item); cards.append(c); }
for (const c of cards.children) c._paint();
document.getElementById("filter").addEventListener("change", applyFilter);
document.getElementById("export").addEventListener("click", () => {
  const items = DATA.map(i => ({ osm: i.osm, ...state[i.osm],
    entrances: state[i.osm].entrances.map(e => ({ lat: +e.lat.toFixed(6), lon: +e.lon.toFixed(6), src: e.src })) }));
  const blob = new Blob([JSON.stringify({ version: 1, exported: new Date().toISOString(), items }, null, 1)],
                        { type: "application/json" });
  const a = el("a", { href: URL.createObjectURL(blob), download: "wayfinding_review.json" });
  document.body.append(a); a.click(); a.remove();
});
progress();
</script>
</body>
</html>
"""


if __name__ == "__main__":
    raise SystemExit(main())

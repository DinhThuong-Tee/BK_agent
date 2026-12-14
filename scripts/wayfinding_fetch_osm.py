"""Tải dữ liệu OpenStreetMap quanh phường Bách Khoa (ranh giới cũ) cho skill Chỉ đường.

Chạy một lần, offline với app (app không gọi dịch vụ bản đồ nào khi chạy):

    .\\.venv\\Scripts\\python.exe -X utf8 scripts/wayfinding_fetch_osm.py

Ghi `data/wayfinding/osm_raw.json` (gitignored, dạng JSON của Overpass: node/way/relation kèm tọa độ), ranh giới
phường cũ `old_ward.json` và vùng trường `campus_raw.json` (`--campus-only`: chỉ tải lại vùng trường).
Các file dẫn xuất được commit nằm ở `config/wayfinding/` (dựng bằng `scripts/wayfinding_build.py`).
Dữ liệu © OpenStreetMap contributors, giấy phép ODbL.
"""

from __future__ import annotations

import argparse
import json
import sys
import time
from pathlib import Path

import httpx

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "wayfinding" / "osm_raw.json"
WARD_OUT = ROOT / "data" / "wayfinding" / "old_ward.json"
CAMPUS_OUT = ROOT / "data" / "wayfinding" / "campus_raw.json"
# Vùng «Đại học Bách khoa Hà Nội» (amenity=university, multipolygon nhiều mảnh). OSM không vẽ tường quanh trường,
# nên ranh giới vùng này thay cho tường khi nối điểm vào đồ thị (docs/wayfinding_plan.md, quyết định 16).
CAMPUS_RELATION = 16092230

# Khung bao rộng hơn phường Bách Khoa cũ một chút (nam, tây, bắc, đông): lấy đủ các phố bao quanh
# (Đại Cồ Việt, Giải Phóng, Lê Thanh Nghị, Trần Đại Nghĩa, Tạ Quang Bửu) để tìm đường không bị cụt ở mép.
BBOX = (20.9955, 105.8380, 21.0105, 105.8560)

MIRRORS = (
    "https://overpass-api.de/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
    "https://maps.mail.ru/osm/tools/overpass/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
)

USER_AGENT = "campus-wayfinding-extract/1.0"


def query(bbox: tuple[float, float, float, float]) -> str:
    s, w, n, e = bbox
    box = f"({s},{w},{n},{e})"
    return f"""[out:json][timeout:90];
(
  way["highway"]{box};
  way["building"]{box};
  relation["building"]{box};
  way["amenity"]{box};
  way["leisure"]{box};
  way["landuse"]{box};
  way["natural"="water"]{box};
  way["barrier"]{box};
  node["entrance"]{box};
  node["barrier"="gate"]{box};
  node["addr:housenumber"]{box};
  way["addr:housenumber"]{box};
  node["name"]{box};
  relation["boundary"="administrative"]{box};
);
out body geom;
"""


def old_ward_query() -> str:
    """Ranh giới phường Bách Khoa trước khi sắp xếp năm 2025 (OSM relation 11367528), lấy từ lịch sử OSM."""
    return """[out:json][timeout:90][date:"2025-03-01T00:00:00Z"];
rel["boundary"="administrative"]["name"="Phường Bách Khoa"](20.99,105.83,21.02,105.87);
out geom;
"""


def campus_query() -> str:
    return f"""[out:json][timeout:60];
relation({CAMPUS_RELATION});
out body geom;
"""


def fetch(bbox: tuple[float, float, float, float] | None, rounds: int = 4, text: str | None = None) -> dict:
    data = {"data": text if text is not None else query(bbox)}
    wait = 10.0
    last = ""
    for attempt in range(rounds):
        for url in MIRRORS:
            try:
                response = httpx.post(url, data=data, headers={"User-Agent": USER_AGENT}, timeout=120)
            except httpx.HTTPError as exc:
                last = f"{url}: {exc}"
                print(f"  lỗi mạng {last}", file=sys.stderr)
                continue
            if response.status_code == 200 and response.text.lstrip().startswith("{"):
                payload = response.json()
                if payload.get("elements"):
                    print(f"  lấy từ {url}")
                    return payload
                last = f"{url}: không có phần tử nào"
            else:
                last = f"{url}: HTTP {response.status_code}"
            print(f"  {last}", file=sys.stderr)
        print(f"  vòng {attempt + 1} hỏng, chờ {wait:.0f}s", file=sys.stderr)
        time.sleep(wait)
        wait *= 2
    raise SystemExit(f"Không tải được dữ liệu OSM ({last})")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--output", type=Path, default=OUT)
    parser.add_argument("--skip-ward", action="store_true", help="không tải lại ranh giới phường cũ")
    parser.add_argument("--campus-only", action="store_true", help="chỉ tải lại vùng trường (campus_raw.json)")
    args = parser.parse_args()
    campus = fetch(None, text=campus_query())
    CAMPUS_OUT.parent.mkdir(parents=True, exist_ok=True)
    CAMPUS_OUT.write_text(json.dumps(campus, ensure_ascii=False), encoding="utf-8")
    print(f"Đã ghi {CAMPUS_OUT}")
    if args.campus_only:
        return
    if not args.skip_ward:
        ward = fetch(None, text=old_ward_query())
        WARD_OUT.parent.mkdir(parents=True, exist_ok=True)
        WARD_OUT.write_text(json.dumps(ward, ensure_ascii=False), encoding="utf-8")
        print(f"Đã ghi {WARD_OUT}")
    payload = fetch(BBOX)
    payload["bk_bbox"] = list(BBOX)
    args.output.parent.mkdir(parents=True, exist_ok=True)
    args.output.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    kinds: dict[str, int] = {}
    for element in payload["elements"]:
        kinds[element["type"]] = kinds.get(element["type"], 0) + 1
    print(f"Đã ghi {args.output} ({kinds}, OSM base {payload.get('osm3s', {}).get('timestamp_osm_base')})")


if __name__ == "__main__":
    main()

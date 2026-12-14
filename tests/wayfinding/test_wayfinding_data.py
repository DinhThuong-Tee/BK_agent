"""Kiểm tra dữ liệu skill Chỉ đường trong config/wayfinding/ (dựng bằng scripts/wayfinding_build.py)."""

from __future__ import annotations

import json
import math
import unittest
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "config" / "wayfinding"
M_LAT = 111_320.0
M_LON = 111_320.0 * math.cos(math.radians(21.0045))


def load(name: str) -> dict:
    return json.loads((DATA / name).read_text(encoding="utf-8"))


def dist_m(a: tuple[float, float], b: tuple[float, float]) -> float:
    return math.hypot((a[0] - b[0]) * M_LAT, (a[1] - b[1]) * M_LON)


class WayfindingDataTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = load("graph.json")
        cls.basemap = load("basemap.json")
        cls.ward = load("ward.json")
        cls.addresses = load("addresses.json")
        cls.places = yaml.safe_load((DATA / "places.yaml").read_text(encoding="utf-8"))["places"]

    def test_every_file_credits_osm(self) -> None:
        for payload in (self.graph, self.basemap, self.ward, self.addresses):
            self.assertIn("OpenStreetMap", payload["meta"]["source"])
        self.assertIn("OpenStreetMap", (DATA / "places.yaml").read_text(encoding="utf-8").splitlines()[0])

    def test_ward_is_closed_ring(self) -> None:
        self.assertTrue(self.ward["rings"])
        for ring in self.ward["rings"]:
            self.assertGreater(len(ring), 3)
            self.assertEqual(ring[0], ring[-1])

    def test_graph_is_one_main_component(self) -> None:
        adj: dict[str, set[str]] = {}
        for e in self.graph["edges"]:
            adj.setdefault(str(e["a"]), set()).add(str(e["b"]))
            adj.setdefault(str(e["b"]), set()).add(str(e["a"]))
        seen: set[str] = set()
        best = 0
        for start in adj:
            if start in seen:
                continue
            stack, size = [start], 0
            seen.add(start)
            while stack:
                u = stack.pop()
                size += 1
                for v in adj[u]:
                    if v not in seen:
                        seen.add(v)
                        stack.append(v)
            best = max(best, size)
        self.assertGreaterEqual(best / len(adj), 0.95)
        for e in self.graph["edges"]:
            self.assertGreater(e["len"], 0)
            self.assertGreaterEqual(len(e["geom"]), 2)

    def test_places_have_unique_osm_and_valid_fields(self) -> None:
        ids = [p["osm"] for p in self.places]
        self.assertEqual(len(ids), len(set(ids)))
        for p in self.places:
            self.assertIn(p["kind"], {"building", "gate", "gate_group", "landmark", "bus_stop"}, p["name"])
            self.assertTrue(20.99 < p["lat"] < 21.02 and 105.83 < p["lon"] < 105.87, p["name"])
            self.assertIsInstance(p["aliases"], list)
            self.assertIn("reviewed", p)

    def test_core_buildings_present(self) -> None:
        codes = {p["code"] for p in self.places if p["campus"]}
        for code in ("C1", "C2", "C7", "C9", "C10", "D3", "D3-5", "D5", "D6", "D7", "D8", "D9", "TC", "B1"):
            self.assertIn(code, codes)
        names = {p["name"] for p in self.places}
        self.assertIn("Thư viện Tạ Quang Bửu", names)
        self.assertIn("Cổng Parabol", names)

    def test_campus_places_reach_walk_graph(self) -> None:
        nodes = [(n["lat"], n["lon"]) for n in self.graph["nodes"].values()]
        for p in self.places:
            if not p["campus"] or p.get("hidden"):
                continue
            nearest = min(dist_m((p["lat"], p["lon"]), q) for q in nodes)
            self.assertLess(nearest, 80, p["name"])

    def test_addresses_have_street_and_number(self) -> None:
        self.assertGreater(len(self.addresses["rows"]), 50)
        for row in self.addresses["rows"]:
            self.assertTrue(row["street"] and row["number"])


if __name__ == "__main__":
    unittest.main()

"""Trang duyệt mốc của skill Chỉ đường: áp kết quả vào places.yaml, và dựng lại không làm mất phần sửa tay."""
import json
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import yaml

from scripts import wayfinding_build, wayfinding_review

PLACES = """# Tòa và mốc cho skill Chỉ đường.
# Sửa tay được: …
places:
- osm: w1
  name: Tòa thử
  code: T1
  aliases: []
  kind: building
  campus: true
  levels: null
  lat: 21.0
  lon: 105.0
  entrances:
  - lat: 21.0001
    lon: 105.0
  units: []
  reviewed: false
- osm: w2
  name: Tòa khác
  code: T2
  aliases: []
  kind: building
  campus: true
  levels: 3
  lat: 21.001
  lon: 105.001
  entrances: []
  units: []
  reviewed: false
"""


class ApplyTest(unittest.TestCase):
    def setUp(self):
        self.dir = Path(tempfile.mkdtemp())
        self.places = self.dir / "places.yaml"
        self.places.write_bytes(PLACES.replace("\n", "\r\n").encode("utf-8"))
        patcher = mock.patch.object(wayfinding_review, "PLACES", self.places)
        patcher.start()
        self.addCleanup(patcher.stop)

    def run_apply(self, items, dry_run=False):
        path = self.dir / "result.json"
        path.write_text(json.dumps({"version": 1, "items": items}, ensure_ascii=False), encoding="utf-8")
        return wayfinding_review.apply(path, dry_run)

    def loaded(self):
        return {p["osm"]: p for p in yaml.safe_load(self.places.read_text(encoding="utf-8"))["places"]}

    def test_fix_row_changes_fields_and_entrances(self):
        changes = self.run_apply([{
            "osm": "w1", "status": "fix", "name": "Tòa thử mới", "code": "T1", "aliases": "nhà thử, Nhà Thử,  tòa T1 ",
            "levels": "5", "note": "", "entrances_changed": True,
            "entrances": [{"lat": 21.00012345, "lon": 105.0001, "src": "new"}],
        }])
        self.assertIn("T1: tên «Tòa thử» → «Tòa thử mới»", changes)
        place = self.loaded()["w1"]
        self.assertEqual(place["name"], "Tòa thử mới")
        self.assertEqual(place["aliases"], ["nhà thử", "tòa T1"])
        self.assertEqual(place["levels"], 5)
        self.assertEqual(place["entrances"], [{"lat": 21.000123, "lon": 105.0001, "kind": "manual"}])
        self.assertTrue(place["entrances_manual"])
        self.assertTrue(place["reviewed"])
        raw = self.places.read_bytes().decode("utf-8")
        self.assertTrue(raw.startswith("# Tòa và mốc cho skill Chỉ đường.\r\n# Sửa tay được: …\r\nplaces:\r\n"))
        self.assertNotIn("\n", raw.replace("\r\n", ""))

    def test_ok_row_only_marks_reviewed_and_keeps_osm_entrances(self):
        changes = self.run_apply([{
            "osm": "w2", "status": "ok", "name": "Tòa khác", "code": "T2", "aliases": [], "levels": 3, "note": "",
            "entrances": [], "entrances_changed": False,
        }])
        self.assertEqual(changes, ["T2: đã duyệt"])
        places = self.loaded()
        self.assertTrue(places["w2"]["reviewed"])
        self.assertNotIn("entrances_manual", places["w2"])
        self.assertFalse(places["w1"]["reviewed"])
        self.assertEqual(len(places["w1"]["entrances"]), 1)

    def test_unreviewed_rows_unknown_ids_and_dry_run(self):
        before = self.places.read_bytes()
        changes = self.run_apply([
            {"osm": "w1", "status": "", "name": "Đổi"},
            {"osm": "w9", "status": "ok"},
            {"osm": "w2", "status": "ok", "name": "Tòa khác", "code": "T2", "levels": 3},
        ], dry_run=True)
        self.assertEqual(changes, ["BỎ QUA w9: không có trong places.yaml", "T2: đã duyệt"])
        self.assertEqual(self.places.read_bytes(), before)

    def test_nothing_to_change_leaves_the_file_alone(self):
        before = self.places.read_bytes()
        self.assertEqual(self.run_apply([]), [])
        self.assertEqual(self.places.read_bytes(), before)


class KeepManualTest(unittest.TestCase):
    def test_rebuild_keeps_reviewed_fields_and_manual_entrances(self):
        item = {"osm": "w1", "name": "OSM", "code": "X", "aliases": [], "entrances": [{"lat": 1, "lon": 2}]}
        prev = {"osm": "w1", "name": "Tên đã duyệt", "code": "C1", "aliases": ["a"], "reviewed": True,
                "entrances": [{"lat": 3, "lon": 4, "kind": "manual"}], "entrances_manual": True}
        wayfinding_build.keep_manual(item, prev)
        self.assertEqual(item["name"], "Tên đã duyệt")
        self.assertEqual(item["code"], "C1")
        self.assertEqual(item["entrances"], [{"lat": 3, "lon": 4, "kind": "manual"}])
        self.assertTrue(item["entrances_manual"])

    def test_rebuild_takes_fresh_osm_entrances_when_none_were_set_by_hand(self):
        item = {"osm": "w1", "name": "OSM", "entrances": [{"lat": 1, "lon": 2}]}
        wayfinding_build.keep_manual(item, {"osm": "w1", "entrances": [{"lat": 9, "lon": 9}], "reviewed": True})
        self.assertEqual(item["entrances"], [{"lat": 1, "lon": 2}])
        self.assertNotIn("entrances_manual", item)
        wayfinding_build.keep_manual(item, None)
        self.assertEqual(item["name"], "OSM")


class RealDataTest(unittest.TestCase):
    def test_the_page_covers_the_57_campus_places_and_the_file_is_in_dump_form(self):
        self.assertEqual(len(wayfinding_review.reviewable()), 57)
        raw = wayfinding_review.PLACES.read_bytes().decode("utf-8").replace("\r\n", "\n")
        header = "".join(line + "\n" for line in raw.splitlines() if line.startswith("#"))
        dumped = header + yaml.safe_dump(yaml.safe_load(raw), allow_unicode=True, sort_keys=False, width=120)
        self.assertEqual(raw, dumped, "places.yaml phải ở dạng dump của wayfinding_review.write, để áp kết quả duyệt không đổi chỗ khác")


if __name__ == "__main__":
    unittest.main()

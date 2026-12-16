"""Mọi địa điểm trong config/wayfinding/places.yaml đều tìm được đường đi bộ từ một cổng trường.

Bắt lỗi nối điểm vào mảnh rời của đồ thị: Sân vận động từng nối vào một cạnh hai nút nên «chưa tìm được đường» từ
mọi nơi (review skill 2026-12-08)."""
import unittest

from mcp_servers.services.wayfinding import graph, places


class EveryPlaceIsReachable(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.graph = graph.load()
        gates = [gate for gate in places.gates() if gate.campus] or list(places.gates())
        cls.sources = [snap for gate in gates for snap in cls.graph.snaps_for(gate)]

    def test_snaps_stay_on_the_main_component(self) -> None:
        for place in places.load():
            for snap in self.graph.snaps_for(place):
                edge = self.graph.edges[snap.edge]
                self.assertIn(edge.a, self.graph.main, place.name)

    def test_every_place_routes_from_a_gate(self) -> None:
        self.assertTrue(self.sources)
        unreachable = [place.name for place in places.load()
                       if self.graph.route(self.sources, self.graph.snaps_for(place)) is None]
        self.assertEqual(unreachable, [])


if __name__ == "__main__":
    unittest.main()

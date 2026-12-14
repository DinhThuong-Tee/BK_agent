"""Chỉ đường (skill wayfinding, bước W1 của docs/wayfinding_plan.md): parser phòng, tìm đường, chỉ dẫn bằng chữ.

Lệnh /chiduong đã bỏ (chủ dự án, 2026-12-11): câu thường như «chỉ đường đến D9 từ cổng Parabol» đi qua route từ khóa."""
from unittest.mock import patch
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient

from app.core.chat import api as chat_api
from app.core.chat import commands
from app.core.tasks import intents as task_intents
from app.main import app
from skills.wayfinding.scripts import addresses, directions, next_class, places, render
from skills.wayfinding.scripts import graph as graph_mod


@pytest.fixture(autouse=True)
def image_folder(tmp_path, monkeypatch):
    """Ảnh dẫn đường của test ghi vào thư mục tạm, không vào data/wayfinding/out."""
    monkeypatch.setattr(render, "OUT", tmp_path / "out")
    return tmp_path / "out"


@pytest.mark.parametrize("text, code, room, floor", [
    ("D3-5-301", "D3-5", "301", 3),
    ("D35 301", "D3-5", "301", 3),
    ("d3.5-301", "D3-5", "301", 3),
    ("phòng 301 nhà D3-5", "D3-5", "301", 3),
    ("D3-501", "D3", "501", 5),
    ("TC-208", "TC", "208", 2),
    ("c7 204", "C7", "204", 2),
    ("D8 1004", "D8", "1004", 10),
    ("B1-203", "B1", "203", 2),
    ("D9", "D9", None, None),
])
def test_room_codes(text, code, room, floor):
    found = places.find(text)
    assert found is not None
    assert (found.place.code, found.room, found.floor) == (code, room, floor)
    assert found.place.campus


@pytest.mark.parametrize("text, name", [
    ("thư viện", "Thư viện Tạ Quang Bửu"),
    ("Ban Đào tạo", "C1"),               # đơn vị đặt trong tòa (OSM) → tòa đó
    ("cổng parabol", "Cổng Parabol"),
    ("ky tuc xa B5", "Ký túc xá B5"),    # gõ không dấu
    ("Nhà ăn A1-5", "Nhà ăn A1-5"),      # tên dài thắng mã A1 của khu dân cư
])
def test_named_places(text, name):
    found = places.find(text)
    assert found is not None and found.place.name == name


def test_unknown_place_is_none():
    assert places.find("xyz") is None
    assert places.find("") is None


@pytest.mark.parametrize("args, dest, origin", [
    ("D3-5 301 từ cổng Parabol", "D3-5 301", "cổng Parabol"),
    ("từ thư viện đến D9-105", "D9-105", "thư viện"),
    ("đến C7 từ B5", "C7", "B5"),
    ("tới TC-208", "TC-208", ""),
])
def test_split_destination_and_origin(args, dest, origin):
    assert directions.split(args) == (dest, origin)


def route_between(a: str, b: str):
    world = graph_mod.load()
    pa, pb = places.find(a).place, places.find(b).place
    return world.route(world.snaps_for(pa), world.snaps_for(pb))


def test_building_without_entrance_tries_its_outline():
    # Nối theo tâm D9 làm tuyến vòng ra khu phía sau (~874 m); thử các đỉnh viền tòa cho tuyến ~470 m.
    route = route_between("C1", "D9")
    assert route is not None and route.length < 600


def test_route_is_continuous_and_matches_length():
    route = route_between("cổng Parabol", "D3-5")
    assert route is not None
    for before, after in zip(route.pieces, route.pieces[1:]):
        assert places.dist_m(before.geom[-1], after.geom[0]) < 1.0
    assert abs(sum(p.length for p in route.pieces) - route.length) < 2.0


def test_closed_gates_are_never_crossed():
    world = graph_mod.load()
    assert world.blocked, "dữ liệu có cổng access=no"
    route = route_between("thư viện", "TC")
    nodes = set()
    for piece in route.pieces:
        nodes.update(piece.geom)
    blocked_points = {world.nodes[n] for n in world.blocked}
    assert not (blocked_points & nodes)


def test_answer_with_route_has_steps_floor_link_and_credit():
    text, status, actions = directions.answer("D3-5-301 từ cổng Parabol")
    assert status == "done"
    assert "**Từ Cổng Parabol đến tòa D3-5, phòng 301 (tầng 3)**" in text
    assert "Phòng 301 ở tầng 3." in text
    assert "qua Cổng Parabol" not in text  # đang đứng ở cổng đó
    assert "https://www.google.com/maps/dir/?api=1" in text and "travelmode=walking" in text
    assert "OpenStreetMap" in text
    assert "1. " in text


def test_answer_asks_where_the_student_is():
    text, status, actions = directions.answer("D9")
    assert status == "needs_information"
    assert "tòa D9" in text and "Bạn đang đứng ở đâu" in text
    assert [a["type"] for a in actions] == ["route_origin_picker"]


def test_answer_unknown_destination():
    text, status = directions.answer("phòng gym bí mật")
    assert status == "needs_information" and "chưa nhận ra" in text


def test_pin_outside_the_ward_only_gets_a_link():
    text, status = directions.answer("C1 từ 21.0300,105.8500")
    assert status == "done" and "ngoài phạm vi" in text and "google.com/maps" in text
    assert "1. " not in text


def test_pin_inside_the_ward_is_routed():
    text, status, _ = directions.answer("B1 từ 21.0050,105.8417")
    assert status == "done" and "Từ điểm bạn ghim đến tòa B1" in text


def test_unknown_origin_offers_the_map():
    text, status, actions = directions.answer("D9 từ chỗ nào đó lạ")
    assert status == "needs_information" and "chưa nhận ra" in text
    assert actions[0]["type"] == "route_origin_picker" and actions[0]["destination"] == "D9"


def test_same_place():
    text, status = directions.answer("C1 từ C1")[:2]
    assert status == "done" and "đang ở tòa C1 rồi" in text


def test_chiduong_is_no_longer_a_command():
    assert commands.parse("/chiduong D9 từ C1") is None


@pytest.fixture
def client():
    with TestClient(app) as http, \
         patch.object(task_intents, "semantic_extract", side_effect=AssertionError("the keyword route never asks the model")), \
         patch.object(chat_api, "select_skills", side_effect=AssertionError("the keyword route never picks a user skill")):
        yield http


def test_chat_answers_without_a_model(client):
    response = client.post("/v1/chat", json={"question": "chỉ đường đến TC-208 từ thư viện",
                                             "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "tòa TC, phòng 208 (tầng 2)" in body["answer"]
    assert body["task_status"] == "done"


# --- W2: ảnh dẫn đường ------------------------------------------------------------------------------------------

def test_route_answer_carries_a_route_map_image(image_folder):
    text, status, actions = directions.answer("TC-208 từ thư viện")
    assert status == "done" and len(actions) == 1
    action = actions[0]
    assert action["type"] == "route_map" and action["image_url"].startswith("/v1/wayfinding/image/")
    assert action["minutes"] >= 1 and action["distance_m"] > 100
    assert action["maps_url"].startswith("https://www.google.com/maps/dir/?api=1")
    image = action["image_url"].rsplit("/", 1)[1]
    path = image_folder / f"{image}.png"
    from PIL import Image
    with Image.open(path) as picture:
        assert picture.size == (render.WIDTH, render.HEIGHT)
    # Cùng tuyến thì cùng ảnh, không vẽ lại.
    with patch.object(render, "_save", side_effect=AssertionError("drawn again")):
        assert directions.answer("TC-208 từ thư viện")[2][0]["image_url"] == action["image_url"]


def test_a_failed_drawing_keeps_the_text_answer(monkeypatch):
    monkeypatch.setattr(render, "render", lambda *a, **k: (_ for _ in ()).throw(OSError("disk full")))
    text, status, actions = directions.answer("D3-5-301 từ cổng Parabol")
    assert status == "done" and actions == [] and "Phòng 301 ở tầng 3." in text


PNG_MAGIC = bytes([0x89]) + b"PNG"


@pytest.mark.parametrize("image", ["../secret", "abc", "A" * 20, "0" * 21, "x" * 20])
def test_image_ids_never_leave_the_folder(image):
    assert render.path_of(image) is None


def test_image_api_serves_only_drawn_images(client):
    _, _, actions = directions.answer("D9-105 từ C1")
    url = actions[0]["image_url"]
    ok = client.get(url)
    assert ok.status_code == 200 and ok.headers["content-type"] == "image/png" and ok.content.startswith(PNG_MAGIC)
    assert client.get("/v1/wayfinding/image/" + "0" * 20).status_code == 404
    assert client.get("/v1/wayfinding/image/..%2F..%2Fsecret").status_code == 404


def test_chat_answer_validates_the_route_map_action(client):
    response = client.post("/v1/chat", json={"question": "chỉ đường đến D3-5-301 từ cổng Parabol",
                                             "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200, response.text
    actions = response.json()["actions"]
    assert [a["type"] for a in actions] == ["route_map"]
    assert set(actions[0]) == {"type", "image_url", "alt", "distance_m", "minutes", "maps_url"}


# --- W3: số nhà, ghim trên ảnh nền ------------------------------------------------------------------------------

@pytest.mark.parametrize("text, number, lane, street", [
    ("số 12 Tạ Quang Bửu", "12", None, "ta quang buu"),
    ("12 phố Tạ Quang Bửu", "12", None, "ta quang buu"),
    ("so 30 tran dai nghia", "30", None, "tran dai nghia"),
    ("nhà 5 ngõ 40 Tạ Quang Bửu", "5", "40", "ta quang buu"),
    ("40/12 Tạ Quang Bửu", "12", "40", "ta quang buu"),
    ("số 26A Lê Thanh Nghị", "26A", None, "le thanh nghi"),
])
def test_addresses_are_parsed(text, number, lane, street):
    found = addresses.parse(text)
    assert found is not None and (found.number, found.lane, found.street) == (number, lane, street)


@pytest.mark.parametrize("text", ["cổng ngõ 40 Tạ Quang Bửu", "Cổng Trần Đại Nghĩa", "thư viện",
                                  "Tạ Quang Bửu", "D3-5", "12 phố Xyz"])
def test_places_and_bare_streets_are_not_addresses(text):
    assert addresses.parse(text) is None


def test_address_found_exactly_in_osm():
    found = addresses.locate(addresses.parse("nhà 5 ngõ 40 Tạ Quang Bửu"))
    assert found is not None and found.note == "" and places.dist_m(found.point, (21.003212, 105.846267)) < 1


def test_address_interpolated_between_same_side_numbers():
    found = addresses.locate(addresses.parse("số 100 Lê Thanh Nghị"))
    assert found is not None and "ước lượng giữa số" in found.note


def test_lane_without_numbers_starts_at_its_mouth():
    found = addresses.locate(addresses.parse("15 ngõ 17 Tạ Quang Bửu"))
    assert found is not None and "đầu ngõ" in found.note


def test_far_number_is_not_guessed():
    assert addresses.locate(addresses.parse("999 Giải Phóng")) is None


def test_typo_street_rows_join_the_right_street():
    # OSM có một số nhà ghi phố «ần Đại Nghĩa»: được ghép vào Trần Đại Nghĩa, không thành một phố riêng.
    _, table = addresses._data()
    assert (None, "an dai nghia") not in table


def test_answer_routes_from_a_house_number():
    text, status, actions = directions.answer("D9 từ số 12 Tạ Quang Bửu")
    assert status == "done" and "**Từ số 12 Tạ Quang Bửu đến tòa D9**" in text
    assert "ước lượng giữa số" in text and actions[0]["type"] == "route_map"


def test_house_in_a_lane_starts_along_that_lane():
    # Lối đi bộ song song gần nhà hơn nhưng không nối với ngõ ở đó: tuyến phải đi theo ngõ 40 ngay từ đầu.
    text = directions.answer("C1 từ 5 ngõ 40 Tạ Quang Bửu")[0]
    assert "1. Đi theo Ngõ 40 Phố Tạ Quang Bửu" in text and "Quay lại" not in text


def test_unknown_house_number_asks_for_a_landmark_and_offers_the_map():
    text, status, actions = directions.answer("D9 từ 999 Giải Phóng")
    assert status == "needs_information" and "số 999 Giải Phóng" in text
    assert actions[0]["type"] == "route_origin_picker"


def test_basemap_covers_the_ward_and_is_drawn_once(image_folder):
    image, bounds = render.basemap()
    path = image_folder / f"{image}.png"
    from PIL import Image
    with Image.open(path) as picture:
        assert picture.size == (render.WIDTH, render.HEIGHT)
    for ring in places.ward_rings():
        for lat, lon in ring:
            assert bounds["south"] < lat < bounds["north"] and bounds["west"] < lon < bounds["east"]
    # Ảnh chiếu thẳng: tỉ lệ khung theo mét bằng tỉ lệ ảnh, nên trang web đổi điểm bấm ra tọa độ tuyến tính.
    wide = (bounds["east"] - bounds["west"]) * places.M_LON
    tall = (bounds["north"] - bounds["south"]) * places.M_LAT
    assert abs(wide / tall - render.WIDTH / render.HEIGHT) < 1e-6
    from unittest import mock
    with mock.patch.object(render, "_save", side_effect=AssertionError("drawn again")):
        assert render.basemap()[0] == image


def test_picked_point_round_trip():
    # Điểm bấm trên thẻ thành «Chỉ đường đến D9 từ lat,lon»; câu đó chỉ đường từ điểm ghim.
    _, _, actions = directions.answer("D9")
    picker = actions[0]
    lat = picker["north"] - 0.55 * (picker["north"] - picker["south"])
    lon = picker["west"] + 0.3 * (picker["east"] - picker["west"])
    text, status, _ = directions.answer(f"{picker['destination']} từ {lat:.6f},{lon:.6f}")
    assert status == "done" and "Từ điểm bạn ghim đến tòa D9" in text


def test_chat_answer_validates_the_picker_action(client):
    response = client.post("/v1/chat", json={"question": "chỉ đường đến TC-208",
                                             "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200, response.text
    actions = response.json()["actions"]
    assert [a["type"] for a in actions] == ["route_origin_picker"]
    assert client.get(actions[0]["image_url"]).status_code == 200


# --- W4: route từ khóa ------------------------------------------------------------------------------------------

@pytest.mark.parametrize("text, dest, origin", [
    ("Chỉ đường cho mình đến D9 từ cổng Parabol với", "D9", "cổng Parabol"),
    ("từ C1 đi sang D3-5 thế nào ạ", "D3-5", "C1"),
    ("tôi đang ở số 12 Tạ Quang Bửu, đi tới D9 như nào", "D9", "số 12 Tạ Quang Bửu"),
    ("em đang đứng ở cổng Parabol, chỉ đường tới D3-5-301", "D3-5-301", "cổng Parabol"),
    ("làm sao để đi tới thư viện thế nào", "thư viện", ""),
])
def test_plain_sentences_split_without_filler(text, dest, origin):
    assert directions.split(text) == (dest, origin)


def test_keyword_route_answers_a_plain_sentence_without_a_model(client):
    response = client.post("/v1/chat", json={"question": "Chỉ đường cho mình đến D3-5-301 từ cổng Parabol với",
                                             "session_id": str(uuid4()), "request_id": str(uuid4())})
    assert response.status_code == 200, response.text
    body = response.json()
    assert "**Từ Cổng Parabol đến tòa D3-5, phòng 301 (tầng 3)**" in body["answer"]
    assert [a["type"] for a in body["actions"]] == ["route_map"]


def test_where_is_question_is_not_claimed():
    from app.core.skills.api import Turn
    from skills.wayfinding.scripts import routing
    assert routing.match(Turn(question="D9 ở đâu")) is None
    assert routing.match(Turn(question="chỉ đường đến D9", has_attachment=True)) is None


# --- W5: lớp tiếp theo trong lịch đã lưu ------------------------------------------------------------------------

def _saved(*events):
    from datetime import datetime
    from app.core.clock import LOCAL_TZ
    now = datetime(2026, 12, 3, 8, 0, tzinfo=LOCAL_TZ)
    rows = [{"id": f"e{i}", "title": title, "day": day, "start": start, "end": end, "room": room}
            for i, (title, day, start, end, room) in enumerate(events)]
    return now, rows


@pytest.fixture
def calendar(monkeypatch):
    def use(*events):
        now, rows = _saved(*events)
        monkeypatch.setattr(next_class, "_events", lambda: rows)
        monkeypatch.setattr(next_class, "now_local", lambda: now)
    return use


def test_next_class_is_the_earliest_upcoming_with_a_room(calendar):
    calendar(("Giải tích 1", "2026-12-03", "13:00", "15:00", "D9-105"),
             ("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208"),
             ("Họp CLB", "2026-12-03", "08:30", "09:00", ""),          # không ghi phòng: bỏ qua
             ("Đã qua", "2026-12-03", "06:45", "08:15", "C7-204"))     # bắt đầu quá 10 phút trước: bỏ qua
    found = next_class.find()
    assert (found.title, found.room, found.known) == ("Vật lý 1", "TC-208", True)
    assert found.when == "Thứ Năm 03/12 lúc 09:15"


def test_route_to_the_next_class(calendar):
    calendar(("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208"))
    text, status, actions = directions.answer("lớp tiếp theo từ thư viện")
    assert status == "done" and text.startswith("Lớp tiếp theo: **Vật lý 1**, Thứ Năm 03/12 lúc 09:15, phòng TC-208.")
    assert "tòa TC, phòng 208 (tầng 2)" in text and actions[0]["type"] == "route_map"


def test_next_class_without_origin_offers_the_map_for_its_room(calendar):
    calendar(("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208"))
    text, status, actions = directions.answer("chỉ đường đến lớp tiếp theo")
    assert status == "needs_information" and actions[0]["destination"] == "TC-208"


def test_no_saved_class_says_so(calendar):
    calendar()
    text, status = directions.answer("lớp tiếp theo từ C1")
    assert status == "needs_information" and "chưa thấy buổi học nào" in text


def test_unknown_room_is_named_not_guessed(calendar):
    calendar(("Thể dục", "2026-12-03", "09:15", "11:00", "Sân Mỹ Đình"))
    text, status = directions.answer("lớp tiếp theo từ C1")
    assert status == "needs_information" and "chưa nhận ra phòng «Sân Mỹ Đình»" in text


def test_an_earlier_event_in_an_unknown_place_does_not_hide_the_next_class(calendar, monkeypatch):
    """Skills review 2026-12-08: the earliest event with any room won, so «Online» or a personal event hid the class."""
    calendar(("Họp nhóm", "2026-12-03", "08:30", "09:00", "Online"),
             ("Cà phê", "2026-12-03", "08:45", "09:10", "C1-101"),
             ("Vật lý 1", "2026-12-03", "09:15", "11:00", "TC-208"))
    rows = next_class._events()
    rows[2]["event_kind"] = "class"
    found = next_class.find()
    assert (found.title, found.room, found.known) == ("Vật lý 1", "TC-208", True)
    rows[2].pop("event_kind")  # no class marked: the earliest recognised room
    assert next_class.find().title == "Cà phê"


def test_old_images_are_pruned(image_folder):
    import os
    image_folder.mkdir(parents=True, exist_ok=True)
    for i in range(5):
        path = image_folder / f"{i:020x}.png"
        path.write_bytes(PNG_MAGIC)
        os.utime(path, (1_000_000 + i, 1_000_000 + i))
    (image_folder / "notes.txt").write_text("không phải ảnh", encoding="utf-8")
    assert render.prune(keep=2) == 3
    assert sorted(p.name for p in image_folder.iterdir()) == [f"{3:020x}.png", f"{4:020x}.png", "notes.txt"]


def test_prune_keeps_the_images_used_last_and_the_basemap(image_folder):
    """Skills review 2026-12-08: a cached image returned again kept its creation time, so prune removed images still
    in use, the basemap included."""
    import os
    base, _ = render.basemap()
    def route_image():
        return directions.answer("TC-208 từ thư viện")[2][0]["image_url"].rsplit("/", 1)[1]

    reused = route_image()
    for path in image_folder.glob("*.png"):
        os.utime(path, (1_000_000, 1_000_000))  # the basemap and the route image: both old
    for i in range(3):
        newer = image_folder / f"{i:020x}.png"
        newer.write_bytes(PNG_MAGIC)
        os.utime(newer, (2_000_000 + i, 2_000_000 + i))
    assert route_image() == reused  # used again: newest now
    render.prune(keep=2)
    left = {p.stem for p in image_folder.glob("*.png")}
    assert {base, reused} <= left and f"{2:020x}" in left and f"{0:020x}" not in left


def test_labels_keep_off_the_route_and_gates_never_lose_their_name():
    from PIL import Image, ImageDraw
    draw = ImageDraw.Draw(Image.new("RGB", (render.WIDTH * render.SCALE, render.HEIGHT * render.SCALE)))
    labels = render._Labels(draw)
    labels.block_line([(100.0, 500.0), (2300.0, 500.0)], 14)
    # Tòa nằm ngay trên tuyến: nhãn sát tòa đều đè tuyến nên bỏ; tòa cách tuyến một đoạn thì nhãn đặt được.
    assert not labels.put(1200, 500, "C7", render._font(14, True), "#000000")
    assert labels.put(1200, 440, "C7", render._font(14, True), "#000000")
    x0, y0, x1, y1 = labels.boxes[-1]
    assert y1 < 500 - 14
    # Nhãn tòa không có chỗ sát tòa thì bỏ, không đặt xa.
    crowded = render._Labels(draw)
    crowded.block((1000, 400, 1400, 600))
    assert not crowded.put(1200, 500, "Phòng thí nghiệm", render._font(12), "#000000")
    # Chấm cổng chỉ được vẽ khi nhãn cổng đặt được.
    gate = next(p for p in places.gates())
    frame = render._Frame([gate.point])
    full = render._Labels(draw)
    full.block((0, 0, render.WIDTH * render.SCALE, render.HEIGHT * render.SCALE))
    before = draw.im.getpixel(tuple(int(v) for v in frame.px(*gate.point)))
    render._place_labels(draw, frame, full, None)
    assert draw.im.getpixel(tuple(int(v) for v in frame.px(*gate.point))) == before


def test_tran_dai_nghia_is_one_gate_with_two_ways_through():
    named = [g for g in places.gates() if "Trần Đại Nghĩa" in g.name]
    assert [g.name for g in named] == ["Cổng Trần Đại Nghĩa"] and len(named[0].entrances) == 2
    # Tuyến đi qua một trong hai cụm nút cổng vẫn được nói là qua cổng.
    assert "qua Cổng Trần Đại Nghĩa" in directions.answer("D9 từ số 12 Tạ Quang Bửu")[0]


@pytest.mark.parametrize("text, name", [
    ("cổng KTX B3", "Cổng ký túc xá B3-B10"),
    ("cổng B10", "Cổng ký túc xá B3-B10"),
    ("cổng Tạ Quang Bửu", "Cổng ký túc xá B3-B10"),   # tên cũ vẫn gọi được
    ("B3", "Ký túc xá B3"),                           # mã tòa một mình vẫn là tòa
])
def test_dorm_gate_b3_b10(text, name):
    assert places.find(text).place.name == name


def test_places_outside_the_frame_get_no_label(monkeypatch):
    from PIL import Image, ImageDraw
    draw = ImageDraw.Draw(Image.new("RGB", (render.WIDTH * render.SCALE, render.HEIGHT * render.SCALE)))
    gate = places.find("cổng Parabol").place
    monkeypatch.setattr(places, "load", lambda: (gate,))
    # Khung có cổng ngay ngoài mép trái (vẫn trong lề 20% của frame.visible).
    frame = render._Frame([(gate.point[0], gate.point[1] + 0.0017)])
    x, _ = frame.px(*gate.point)
    assert x < 0 and frame.visible([gate.point])
    labels = render._Labels(draw)
    render._place_labels(draw, frame, labels, None)
    assert labels.boxes == []
    # Trong khung thì vẫn có nhãn.
    inside = render._Labels(draw)
    render._place_labels(draw, render._Frame([gate.point]), inside, None)
    assert inside.boxes


@pytest.mark.parametrize("text, name", [
    ("cổng bể bơi", "Cổng bể bơi Bách Khoa"),
    ("cổng ngõ 40 Tạ Quang Bửu", "Cổng bể bơi Bách Khoa"),   # tên cũ vẫn gọi được
    ("bể bơi", "Bể bơi Bách Khoa"),                          # bể bơi một mình là bể bơi, không phải cổng
    ("be boi", "Bể bơi Bách Khoa"),
])
def test_pool_gate(text, name):
    assert places.find(text).place.name == name


def test_dai_co_viet_has_two_gates_and_the_bare_name_takes_the_nearer():
    names = [g.name for g in places.gates() if "Đại Cồ Việt" in g.name]
    assert names == ["Cổng Đại Cồ Việt (phía C2)", "Cổng Đại Cồ Việt (phía HiTech)"]
    assert places.find("cổng Đại Cồ Việt").place.kind == "gate_group"   # không vẽ, không dùng cho «qua cổng»
    assert "**Từ Cổng Đại Cồ Việt (phía C2) đến tòa C2**" in directions.answer("C2 từ cổng Đại Cồ Việt")[0]
    assert "**Từ Cổng Đại Cồ Việt (phía HiTech) đến tòa C3**" in directions.answer("C3 từ cổng Đại Cồ Việt")[0]
    assert "qua Cổng Đại Cồ Việt" not in directions.answer("C1 từ cổng chính")[0]


def test_parabol_gate_is_reviewed():
    assert places.find("cổng Parabol").place.name == "Cổng Parabol"


# ---- khuôn viên có tường: vào trong chỉ qua cổng (quyết định 16) --------------------------------------------------

def _square_world(openings=()):
    """Khu có tường là ô vuông ~110 m; một lối đi trong, một phố ngoài sát tường, một lối qua cổng, một lối không cổng."""
    lat, lon = 21.0, 105.85
    d = 0.001
    ring = [[lat, lon], [lat + d, lon], [lat + d, lon + d], [lat, lon + d], [lat, lon]]
    nodes = {
        "in1": {"lat": lat + 0.0005, "lon": lon + 0.0002}, "in2": {"lat": lat + 0.0005, "lon": lon + 0.0008},
        "out1": {"lat": lat - 0.0001, "lon": lon + 0.0002}, "out2": {"lat": lat - 0.0001, "lon": lon + 0.0008},
        "gate": {"lat": lat, "lon": lon + 0.0008, "gate": {"barrier": "gate"}},
        "far": {"lat": lat - 0.0004, "lon": lon + 0.0002},
    }

    def edge(a, b):
        return {"a": a, "b": b, "name": "", "hw": "footway",
                "geom": [[nodes[a]["lat"], nodes[a]["lon"]], [nodes[b]["lat"], nodes[b]["lon"]]]}

    payload = {"nodes": nodes, "edges": [edge("in1", "in2"), edge("out1", "out2"), edge("out2", "gate"),
                                         edge("gate", "in2"), edge("out1", "in1"), edge("far", "out1")]}
    campus = {"margin_m": 3.0, "areas": [{"ring": ring, "gates": ["gate"]}], "openings": list(openings)}
    return graph_mod.Graph(payload, campus), (lat + 0.0003, lon + 0.0002)


def test_a_way_through_the_wall_without_a_gate_is_dropped_unless_listed_as_an_opening():
    world, _ = _square_world()
    assert world.walls == [("out1", "in1")]
    assert graph_mod.Graph(*_payload_and_campus_with_opening()).walls == []


def _payload_and_campus_with_opening():
    world, _ = _square_world()
    lat, lon = 21.0, 105.85
    nodes = {nid: {"lat": p[0], "lon": p[1], **({"gate": {"barrier": "gate"}} if nid == "gate" else {})}
             for nid, p in world.nodes.items()}
    edges = [{"a": e.a, "b": e.b, "name": "", "hw": "footway", "geom": [list(p) for p in e.geom]} for e in world.edges]
    edges.append({"a": "out1", "b": "in1", "name": "", "hw": "footway",
                  "geom": [[nodes["out1"]["lat"], nodes["out1"]["lon"]], [nodes["in1"]["lat"], nodes["in1"]["lon"]]]})
    ring = [list(p) for p in world.areas[0]]
    return {"nodes": nodes, "edges": edges}, {"margin_m": 3.0, "areas": [{"ring": ring}], "openings": [["in1", "out1"]]}


def test_a_point_inside_the_wall_joins_only_ways_inside_and_the_route_goes_through_the_gate():
    world, inside = _square_world()
    snap = world.snap(inside)
    assert world.edges[snap.edge].a == "in1" and world.edges[snap.edge].b == "in2"
    outside = world.snap((21.0 - 0.0004, 105.85 + 0.0002))
    route = world.route([outside], [snap])
    points = {p for piece in route.pieces for p in piece.geom}
    assert world.nodes["gate"] in points
    # Không có tường thì vẫn nối vào cạnh gần nhất như trước.
    assert graph_mod.Graph({"nodes": {}, "edges": []}).side(inside) is None


def test_every_campus_place_is_reached_from_outside_through_a_gate():
    world = graph_mod.load()
    assert len(world.areas) == 4
    gate_points = [world.nodes[n] for n, info in graph_mod.json.loads(
        (places.DATA / "graph.json").read_text(encoding="utf-8"))["nodes"].items() if info.get("gate")]
    start = world.snaps_for(None, (21.00395, 105.84835))  # ngã ba Tạ Quang Bửu, ngoài trường (ảnh chủ dự án gửi)
    for place in places.load():
        if not place.campus or place.kind in {"gate", "gate_group"}:
            continue
        route = world.route(start, world.snaps_for(place))
        assert route is not None, place.label
        if world.side(place.point) is not None:
            line = [p for piece in route.pieces for p in piece.geom]
            assert any(places.dist_m(g, p) < 1.0 for g in gate_points for p in line), place.label


def test_d9_from_outside_goes_through_a_gate_not_over_the_wall():
    text = directions.answer("D9 từ 21.00395, 105.84835")[0]
    assert "qua Cổng" in text

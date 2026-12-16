"""The wayfinding code as API / MCP tools (``Skill.api_tools``; tools of mcp_servers in mcp_servers/tools/, docs/mcp_plan.md M1).

Read only, the same code as the keyword route and show_directions: places and routes from config/wayfinding/ (OpenStreetMap data, no map
service). An answer that drew a route gives the image's address on this app (``/v1/wayfinding/image/<id>``); the
chat's origin picker card is left out, its question stays in the text.

Deprecated (2026-12-16, docs/mcp_server_plan.md bước 4a): replaced by the tools find_place, get_directions and
next_class of the MCP server mcp_servers (mcp_servers/tools/<tool>/, same results, tests there compare both). Kept,
unchanged, while the app's agent and the old MCP tab still call it; removed only after the owner confirms (bước 4h).
"""
from __future__ import annotations

from pydantic import Field

from app.core.skills.api import AgentTool, ToolArguments
from mcp_servers.services.wayfinding import directions, next_class, places

IMAGE_BASE = "http://127.0.0.1:8000"


class Place(ToolArguments):
    text: str = Field(min_length=1, max_length=120, description='Tòa, phòng hay mốc: "D9", "D3-5 301", "thư viện"')


class Route(ToolArguments):
    destination: str = Field(min_length=1, max_length=120, description='Nơi đến: tòa, phòng, mốc hay "lớp tiếp theo"')
    origin: str = Field("", max_length=120, description="Điểm đi: cổng, tòa, mốc hay số nhà; rỗng thì text hỏi lại")


class NoArguments(ToolArguments):
    pass


def find_place(args: Place) -> dict:
    found = places.find(args.text)
    if found is None:
        return {"found": False, "text": f"Chưa nhận ra «{args.text}» trong khu Bách khoa. {directions.SCOPE}"}
    latitude, longitude = found.place.point
    return {"found": True, "text": directions.where(found), "lat": latitude, "lon": longitude}


def get_directions(args: Route) -> dict:
    text = args.destination + (f" từ {args.origin}" if args.origin.strip() else "")
    text, status, *rest = directions.answer(text)
    images = [IMAGE_BASE + action["image_url"] for action in (rest[0] if rest else ())
              if action.get("type") == "route_map" and action.get("image_url")]
    return {"found": status == "done", "text": text, "images": images}


def find_next_class(args: NoArguments) -> dict:
    found = next_class.find()
    if found is None:
        return {"found": False, "text": "Chưa có buổi học nào có ghi phòng trong 7 ngày tới trong lịch đã lưu trên máy."}
    return {"found": True, "title": found.title, "start": found.start.isoformat(timespec="minutes"), "room": found.room,
            "room_known": found.known, "text": f"{found.title}, {found.when}, phòng {found.room}."}


def _tool(name, description, arguments, run, title) -> AgentTool:
    return AgentTool(name=name, description=description, arguments=arguments, run=run, title=lambda _: title,
                     render=lambda result: result.get("text", ""))


FIND_PLACE = _tool(
    "find_place", "Tìm một tòa, phòng hay mốc trong khu Bách khoa: tên, tầng (với phòng), tọa độ và cổng gần nhất. "
    "Chỉ đọc dữ liệu bản đồ trên máy.", Place, find_place, "Tìm địa điểm")
GET_DIRECTIONS = _tool(
    "get_directions", "Chỉ đường đi bộ trong khu Bách khoa tới một tòa, phòng hay mốc, bằng chữ, "
    "kèm link Google Maps và địa chỉ ảnh tuyến đường khi vẽ được. Thiếu điểm đi thì text hỏi lại.",
    Route, get_directions, "Chỉ đường")
NEXT_CLASS = _tool(
    "next_class", "Buổi học sắp tới (trong 7 ngày) có ghi phòng, từ lịch đã lưu trên máy: tên môn, giờ bắt đầu, phòng. "
    "Không mở cổng QLĐT.", NoArguments, find_next_class, "Tìm lớp tiếp theo")

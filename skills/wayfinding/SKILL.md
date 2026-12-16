---
id: wayfinding
name: Chỉ đường
description: |
  Chỉ đường đi bộ tới một tòa hay phòng trong phường Bách Khoa (khuôn viên Bách khoa và các phố quanh trường), kèm tầng của phòng. Điểm đi là cổng, tòa, mốc, số nhà hoặc điểm bấm trên bản đồ. Dữ liệu bản đồ OpenStreetMap có sẵn trên máy; chỉ đọc. Chạy khi bạn nhờ chỉ đường («chỉ đường đến D9 từ cổng Parabol»).
  Dùng khi:
  - nhờ chỉ đường đi bộ tới một tòa, phòng học (như D3-5-301, TC-208) hay mốc trong khu Bách khoa, từ một cổng, tòa, mốc, số nhà hoặc điểm ghim
  Không dùng khi:
  - hỏi một phòng ban, đơn vị ở đâu mà không nhờ chỉ đường → Hỏi đáp sinh viên
  - hỏi một tòa hay địa điểm ở đâu mà không nhờ chỉ đường («D9 ở đâu») → Hỏi đáp sinh viên
  - nơi ngoài khu Bách khoa (khu tập thể, phố khác) hay một sự kiện («buổi hướng dẫn tân sinh viên») → Hỏi đáp sinh viên
  - tra phòng học của một lớp → Tra cứu thời khóa biểu
---

# Chỉ đường

Chỉ đường đi bộ tới một tòa hay phòng trong phường Bách Khoa (khuôn viên Bách khoa và các phố quanh trường), kèm tầng của phòng. Điểm đi là cổng, tòa, mốc, số nhà hoặc điểm bấm trên bản đồ. Dữ liệu bản đồ OpenStreetMap có sẵn trên máy; chỉ đọc. Chạy khi bạn nhờ chỉ đường («chỉ đường đến D9 từ cổng Parabol»).

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi». Skill này chạy bằng route từ khóa hoặc tool của vòng agent, mô hình hiểu ý định không chọn nó, nên đoạn này chưa vào prompt hiểu ý định.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Chạy bằng route từ khóa hoặc tool `show_directions` của vòng agent, không qua mô hình hiểu ý định.
2. Tìm điểm đi/điểm đến trong danh bạ tòa nhà, tính đường bằng Dijkstra, trả chỉ dẫn chữ và ảnh bản đồ.
3. «Lớp tiếp theo» lấy phòng của buổi học sắp tới trong lịch đã lưu trên máy (`next_class.py`).
4. «Giữa các lớp» («chỉ đường giữa các lớp», `transfers.py`): trong lịch đã lưu, hai buổi học liền nhau (nghỉ dưới
   1 giờ, không chồng giờ) ở hai tòa của trường mà đi bộ lâu hơn giờ nghỉ thì liệt kê, mỗi chuỗi cùng thứ cùng giờ
   một dòng. Giờ đi bộ theo đồ thị chỉ đường, 4,5 km/h, cộng 30 giây mỗi tầng cầu thang (xuống từ tầng của phòng
   trước, lên tới tầng của phòng sau; tầng theo số phòng, phòng không rõ tầng tính như tầng trệt). Khi lịch học đã lưu đổi trong cuộc trò
   chuyện (ghi nhận TKB, đưa lớp vào lịch), hook `turn_notices` (`task_transfers.py`) báo một lần dưới câu trả lời
   các cặp mới; lượt đầu của mỗi phiên chỉ ghi dấu của lịch.

## Action và tool

- Route từ khóa (thứ tự 60), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `scripts/agent_tools.py`): `show_directions` (đích, điểm đi
  nếu có) chạy `directions.answer`, chỉ với đích mà route từ khóa nhận (`routing.destination`); mô hình hiểu ý
  định vẫn không chọn skill này
- Dùng code của skill: `study-profile`, `personal-calendar`

## Tool MCP

Code đọc dùng lại được của skill này là tool MCP của server `wayfinding` (`mcp_servers/wayfinding/`, `http://127.0.0.1:8000/mcp/wayfinding`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__wayfinding__find_place`: Tìm một tòa, phòng hay mốc trong khu Bách khoa: tên, tầng (với phòng), tọa độ và cổng gần nhất.
- `mcp__wayfinding__get_directions`: Chỉ đường đi bộ trong khu Bách khoa tới một tòa, phòng hay mốc, bằng chữ, kèm link Google Maps và địa chỉ ảnh tuyến đường khi vẽ được.
- `mcp__wayfinding__next_class`: Buổi học sắp tới (trong 7 ngày) có ghi phòng, từ lịch đã lưu trên máy: tên môn, giờ bắt đầu, phòng.

## Code (`scripts/`)

Việc của từng tệp ghi ở docstring đầu tệp.

- `addresses.py`
- `agent_tools.py`
- `directions.py`
- `graph.py`
- `image_cleanup.py`
- `next_class.py`
- `places.py`
- `render.py`
- `routes.py`
- `routing.py`
- `skill.py`
- `task_transfers.py`
- `transfers.py`

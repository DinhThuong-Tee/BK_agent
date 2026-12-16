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

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__find_place` | `text` | Hỏi một nơi ở đâu |
| 2 | `mcp__mcp_servers__next_class` | — | Đích là «lớp tiếp theo»: lấy phòng của buổi sắp tới |
| 3 | `mcp__mcp_servers__get_directions` | `destination`, `origin` | Chỉ đường; `found=false` thì hỏi điểm đi rồi gọi lại với `origin` |

| error_code | Làm gì |
|---|---|
| `INVALID_INPUT` | Sửa theo `hint`, gọi lại một lần |
| `NOT_FOUND` | Báo không thấy, không đoán |
| `TIMEOUT` | Tool đọc: gọi lại một lần; tool nháp: không |
| `UPSTREAM_ERROR` | App (cổng 8000) chưa chạy: báo sinh viên |
| `PERMISSION_DENIED` | Làm theo `hint`, không tự làm thay |
| `INTERNAL` | Báo lỗi, không gọi lại |

| Script cũ | Tool mới |
|---|---|
| `skills/wayfinding/scripts/api_tools.py` | `mcp__mcp_servers__find_place`, `mcp__mcp_servers__get_directions`, `mcp__mcp_servers__next_class` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill. Skill này chạy bằng route từ khóa hoặc tool của vòng agent, mô hình hiểu ý định không chọn nó, nên đoạn này chưa vào prompt hiểu ý định.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Chạy bằng route từ khóa hoặc tool `show_directions` của vòng agent, không qua mô hình hiểu ý định.
2. Tìm điểm đi/điểm đến trong danh bạ tòa nhà, tính đường bằng Dijkstra, trả chỉ dẫn chữ và ảnh bản đồ.
3. «Lớp tiếp theo» lấy phòng của buổi học sắp tới trong lịch đã lưu trên máy (`next_class.py` của dịch vụ chỉ đường).
4. «Giữa các lớp» («chỉ đường giữa các lớp», `transfers.py` của dịch vụ chỉ đường): trong lịch đã lưu, hai buổi học liền nhau (nghỉ dưới
   1 giờ, không chồng giờ) ở hai tòa của trường mà đi bộ lâu hơn giờ nghỉ thì liệt kê, mỗi chuỗi cùng thứ cùng giờ
   một dòng. Giờ đi bộ theo đồ thị chỉ đường, 4,5 km/h, cộng 30 giây mỗi tầng cầu thang (xuống từ tầng của phòng
   trước, lên tới tầng của phòng sau; tầng theo số phòng, phòng không rõ tầng tính như tầng trệt). Khi lịch học đã lưu đổi trong cuộc trò
   chuyện (ghi nhận TKB, đưa lớp vào lịch), hook `turn_notices` (`task_transfers.py`) báo một lần dưới câu trả lời
   các cặp mới; lượt đầu của mỗi phiên chỉ ghi dấu của lịch.

## Action và tool

- Route từ khóa (thứ tự 60), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/wayfinding/agent_tools.py`): `show_directions` (đích, điểm đi
  nếu có) chạy `directions.answer`, chỉ với đích mà route từ khóa nhận (`routing.destination`); mô hình hiểu ý
  định vẫn không chọn skill này
- Dùng code của skill: `study-profile`, `personal-calendar`

## Tool MCP

Tool MCP cũ của app (server `wayfinding`, `http://127.0.0.1:8000/mcp/wayfinding`), không chạy thẳng script: `mcp__wayfinding__find_place`, `mcp__wayfinding__get_directions`, `mcp__wayfinding__next_class`.

## Code

`app/skill_runtime/wayfinding/` (app), `mcp_servers/services/wayfinding/` (tool); việc của từng tệp ghi ở docstring đầu tệp.

---
id: study-profile
name: Hồ sơ học tập cá nhân
description: |
  Tra cứu hoặc cập nhật dữ kiện học tập do sinh viên cung cấp; yêu cầu xác nhận trước khi ghi.
  Dùng khi:
  - sinh viên muốn lưu dữ kiện học tập của chính mình: môn đã học hoặc đã đạt, điểm chữ hoặc điểm số, số tín chỉ, môn tiên quyết và môn tương đương, giới hạn tín chỉ, số tín chỉ đã dùng
  - gửi bảng điểm hoặc bảng tiên quyết để lưu
  - xem lại dữ kiện đã lưu: “mình đã qua những môn nào”, “IT1110 mình được mấy điểm”
  - kiểm tra điều kiện học một môn dựa trên dữ kiện đã lưu của chính mình
  - xác nhận thay dữ kiện cũ (“chốt thay thế”)
  Không dùng khi:
  - hỏi cách tính điểm, quy định tiên quyết, thang điểm theo quy chế → Hỏi đáp sinh viên
  - đăng ký lớp → Đăng ký học HUST
  - đưa thời khóa biểu vào lịch nhắc → Lịch cá nhân
actions:
- order: 60
  text: 'index_document: ghi bảng điểm/tiên quyết/tín chỉ/TKB của chính người dùng vào đồ thị. graph_query: đọc dữ liệu đồ thị của họ. Hỏi cách tính điểm hay quy định tiên quyết là advisory.'
---

# Hồ sơ học tập cá nhân

Tra cứu hoặc cập nhật dữ kiện học tập do sinh viên cung cấp; yêu cầu xác nhận trước khi ghi.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__read_graph` | `query` | Đọc hồ sơ học tập đã lưu (môn, điểm, dữ kiện) |
| 2 | `mcp__mcp_servers__upcoming_deadlines` | — | Hạn và lịch sắp đến trong hồ sơ |
| 3 | `mcp__mcp_servers__check_registration` | `course_codes`, `semester` | Kiểm môn tiên quyết và hạn mức tín chỉ trước khi đăng ký |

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
| `skills/study_profile/scripts/agent_data.py` | `mcp__mcp_servers__read_graph` |
| `skills/study_profile/scripts/api_tools.py` | `mcp__mcp_servers__upcoming_deadlines`, `mcp__mcp_servers__check_registration` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Mô hình hiểu ý định (hoặc vòng agent) trích action và dữ kiện; Python kiểm từng trường.
2. Lưu dữ kiện (điểm, tín chỉ, tiên quyết…) vào graph riêng trên máy sau khi sinh viên xác nhận bản xem trước.
3. Câu hỏi về kết quả của chính mình đọc graph (`graph_query`); kiểm điều kiện học dùng `course_checks` (`mcp_servers/services/study_profile/`).
4. Bảng lớp dán từ QLĐT hay chụp ảnh (TKB) được code đọc (`academic_registration/task_registration.py::
   timetable_into_profile`), không theo các dòng lớp mô hình điền: mỗi buổi là một chuỗi lặp theo tuần năm học (bỏ tuần
   không học và ngày lễ, `config/school_calendar.yaml`), giờ theo bảng tiết CTT.

## Action và tool

- Action `index_document` → `TaskAgent.index_document`
- Action `graph_query` → `TaskAgent.graph_query`
- Tool chỉ đọc của vòng agent: `mcp__study_profile__read_graph`

## Tool MCP

Tool MCP cũ của app (server `study_profile`, `http://127.0.0.1:8000/mcp/study_profile`), không chạy thẳng script: `mcp__study_profile__check_registration`, `mcp__study_profile__read_graph`, `mcp__study_profile__upcoming_deadlines`.

## Code

`app/skill_runtime/study_profile/` (app), `mcp_servers/services/study_profile/` (tool); việc của từng tệp ghi ở docstring đầu tệp.

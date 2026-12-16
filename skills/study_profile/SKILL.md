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

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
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

Code đọc dùng lại được của skill này là tool MCP của server `study_profile` (`mcp_servers/study_profile/`, `http://127.0.0.1:8000/mcp/study_profile`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__study_profile__check_registration`: Kiểm một danh sách học phần định đăng ký với hồ sơ học tập đã lưu: điều kiện tiên quyết, môn đã trượt, trần tín chỉ (cùng phép kiểm của bản nháp đăng ký).
- `mcp__study_profile__read_graph`: Đọc môn học, tín chỉ, tiên quyết và dữ liệu cá nhân đã lưu.
- `mcp__study_profile__upcoming_deadlines`: Các hạn (deadline) đã lưu trong hồ sơ học tập rơi vào 3 ngày tới.

## Code

Logic hồ sơ học tập (kho graph `private_graph.py`, đọc `profile_query.py`, kiểm đăng ký `course_checks.py`, các lần
diễn ra `schedule_times.py`) nằm ở `mcp_servers/services/study_profile/` (chuyển khỏi skill ngày 2026-12-16,
`docs/mcp_server_plan.md` bước 4b). Server MCP mới `mcp_servers` (`http://127.0.0.1:8001/mcp`) có cùng ba tool này: `mcp__mcp_servers__check_registration`, `mcp__mcp_servers__read_graph`, `mcp__mcp_servers__upcoming_deadlines` (chạy trong tiến trình server, đọc hồ sơ trên máy). Vòng agent của app vẫn gọi tên cũ ở trên cho tới bước 4h; `api_tools.py` đã deprecated.

`app/skill_runtime/study_profile/` chỉ còn phần app chạy (việc của từng tệp ghi ở docstring đầu tệp), sẽ chuyển ra khỏi skill ở đợt 4g:

- `agent_data.py`
- `api_tools.py` (deprecated)
- `profile_delete.py`
- `skill.py`
- `task_profile.py`

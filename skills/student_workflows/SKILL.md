---
id: student-workflows
name: Tác vụ sinh viên
description: |
  Điều phối tác vụ nhiều bước, xác nhận và tiếp tục công việc đang chờ trong chat.
  Dùng khi:
  - đồng ý thực hiện bản nháp đang mở trong chat (“chốt”, “ok làm đi”, “xác nhận”); app chỉ chốt đúng bản nháp mà trang chat đang hiện
  - hủy bản nháp đang mở trong chat (“hủy”, “thôi không làm nữa”); không xóa lịch đã lưu
  - tiếp tục việc đang dở (“tiếp tục”) hoặc bổ sung thông tin cho việc đó
  - xem các việc/bản nháp đang giữ, quay lại một việc trong số đó
  - yêu cầu nhiều bước dựa trên dữ liệu thật: tìm giờ trống trong lịch rồi xếp lịch, đọc lịch và hồ sơ học tập rồi lên kế hoạch
  - tin nhắn không có chủ đề nào (“vậy có được không”, “trường hợp của em thì sao”) hoặc việc nhờ làm còn thiếu đối tượng: hỏi lại một câu cụ thể (clarify), không đề nghị việc người dùng chưa nhắc
  Không dùng khi:
  - một câu hỏi kiến thức, hay sinh viên kể tình huống của mình (“em bị cảnh báo rồi”, “em muốn nghỉ một thời gian”) → Hỏi đáp sinh viên
  - một việc một bước đã đủ thông tin, như tạo lịch có ngày giờ cụ thể → Lịch cá nhân
---

# Tác vụ sinh viên

Điều phối tác vụ nhiều bước, xác nhận và tiếp tục công việc đang chờ trong chat.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__system__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app gọi cùng tên (mục «Action và tool»).

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__profile__read_memory` | — | Ghi nhớ về sinh viên trước khi lên kế hoạch nhiều bước (tool chung) |
| 2 | `mcp__system__school_week` | `day` | Tuần học của một ngày (tool chung) |
| 3 | `mcp__system__list_skills` | — | Skill nào làm được bước tiếp theo (tool chung); tool của skill đó ghi trong SKILL.md của nó |

| error_code | Làm gì |
|---|---|
| `INVALID_INPUT` | Sửa theo `hint`, gọi lại một lần |
| `NOT_FOUND` | Báo không thấy, không đoán |
| `TIMEOUT` | Tool đọc: gọi lại một lần; tool nháp: không |
| `UPSTREAM_ERROR` | App (cổng 8000) chưa chạy: báo sinh viên |
| `PERMISSION_DENIED` | Làm theo `hint`, không tự làm thay |
| `INTERNAL` | Báo lỗi, không gọi lại |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Giữ các động từ chung của mọi tác vụ: xác nhận, hủy, tiếp tục, làm rõ, chuyển tác vụ, chạy agent.
2. Không tự ghi gì ra ngoài; chỉ chuyển lượt tới skill đang có bản nháp.

## Action và tool

- Action `advisory`
- Action `clarify`
- Action `resume`
- Action `cancel`
- Action `confirm`
- Action `agent_run`
- Action `tasks_list`
- Action `task_switch`
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/student_workflows/agent_tools.py`): `show_waiting_draft` hiện lại thẻ
  của bản nháp đang chờ khi sinh viên nói về nó bằng một câu dài ("thôi hủy cái vừa rồi nha", "ừ cứ tiếp tục đi"), như
  khi gõ "tiếp tục"; sinh viên tự bấm «Cho phép một lần» hoặc «Hủy». Agent không bao giờ chốt hay hủy thay sinh viên;
  "chốt" / "hủy" gõ riêng do code đọc.

## Code

`app/skill_runtime/student_workflows/` (app); việc của từng tệp ghi ở docstring đầu tệp.

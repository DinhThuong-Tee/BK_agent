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
  - một câu hỏi kiến thức, hay sinh viên kể tình huống của mình (“em bị cảnh báo rồi”, “em muốn nghỉ một thời gian”) → Hỏi đáp sinh viên (action advisory)
  - một việc một bước đã đủ thông tin, như tạo lịch có ngày giờ cụ thể → Lịch cá nhân
actions:
- order: 10
  text: 'advisory: hỏi đáp kiến thức/quy chế/quy trình, không làm thay; kể cả câu hỏi nhắc tới đăng ký, hủy lớp, đơn, lịch thi hay một sinh viên giả định (“sinh viên bị cảnh báo đăng ký 24 tín chỉ thì sao”). clarify: cần làm rõ ý định/đối tượng.'
- order: 40
  text: 'confirm: đồng ý thực hiện bảng đang chờ chốt. resume: tiếp tục việc đang chờ. cancel: bỏ tác vụ đang chờ, không xóa lịch đã lưu.'
- order: 70
  text: 'agent_run: yêu cầu tìm giờ trống, chọn giờ phù hợp dựa trên lịch thật, hoặc chuỗi bước đọc lịch/đồ thị rồi lên lịch. query giữ nguyên đầy đủ mục tiêu và điều kiện. Không tự đoán giờ trống thành calendar_add.'
- order: 71
  text: 'tasks_list: xem các công việc/bản nháp đang giữ. task_switch: quay lại một tác vụ trong tasks, target_task_id lấy đúng ID đã có, không tự tạo. Nếu nhiều tác vụ cùng tên thì clarify.'
- order: 72
  text: Khi agent_work đang needs_information/interrupted/paused_limit và người dùng bổ sung cho mục tiêu đó thì agent_run với continuation=true, query giữ mục tiêu và bổ sung. Lệnh tạo lịch thông thường có ngày/giờ cụ thể vẫn dùng calendar_add, không cần agent_run.
---

# Tác vụ sinh viên

Điều phối tác vụ nhiều bước, xác nhận và tiếp tục công việc đang chờ trong chat.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__read_memory` | — | Ghi nhớ về sinh viên trước khi lên kế hoạch nhiều bước (tool chung) |
| 2 | `mcp__mcp_servers__school_week` | `day` | Tuần học của một ngày (tool chung) |
| 3 | `mcp__mcp_servers__list_skills` | — | Skill nào làm được bước tiếp theo (tool chung); tool của skill đó ghi trong SKILL.md của nó |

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
| — (skill không có script đọc dùng lại) | — |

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

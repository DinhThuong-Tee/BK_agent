---
id: student-requests
name: Soạn đơn và email
description: |
  Chọn mẫu, điền thông tin và xem trước đơn/email với đầu mối phù hợp; chỉ gửi email khi bạn bấm xác nhận.
  Dùng khi:
  - sinh viên muốn soạn, viết, tạo, điền một đơn hoặc email gửi đơn vị của Trường
  - mẫu có sẵn: phúc tra điểm; thôi học, rút hồ sơ; tiếp nhận trở lại học; nghỉ học dài hạn (bảo lưu); rút/hủy đăng ký học phần; chuyển ngành/chương trình; hoãn thi cuối kỳ; email hỏi về học phí, học bổng khuyến khích, đăng ký học tập
  - muốn điền đơn ngay trong chat (“cho mình điền đơn phúc tra”, “làm đơn hoãn thi”)
  - muốn gửi email cho phòng ban: app soạn và cho xem trước; chỉ gửi từ hộp thư của sinh viên khi sinh viên bấm «Xác nhận gửi»
  Không dùng khi:
  - hỏi nội dung thủ tục: cần những gì, nộp ở đâu, mất bao lâu, điều kiện được duyệt → Hỏi đáp sinh viên
  - hỏi “học phí bao nhiêu”, “có được học bổng không” (không phải soạn email hỏi) → Hỏi đáp sinh viên
  - hỏi mẫu đơn ở đâu hay xin link tải biểu mẫu → Hỏi đáp sinh viên (trả lời bằng trang chính thức liệt kê mẫu)
  - đăng ký hoặc hủy lớp trên cổng QLĐT → Đăng ký học HUST
  - kết nối hộp thư Gmail/Outlook → Kết nối dịch vụ
---

# Soạn đơn và email

Chọn mẫu, điền thông tin và xem trước đơn/email với đầu mối phù hợp; chỉ gửi email khi bạn bấm xác nhận.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__list_request_templates` | — | Danh sách mẫu đơn; mail chỉ gửi trên thẻ «Xác nhận gửi», không qua MCP |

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
| `skills/student_requests/scripts/student_requests.py` | `mcp__mcp_servers__list_request_templates` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Mở card soạn đơn theo mẫu trong `config/student_request_templates.yaml`.
2. Người nhận, nơi nộp và link biểu mẫu lấy từ bảng thủ tục Ban Đào tạo đã kiểm, không viết cứng.
3. Mặc định chỉ tạo bản nháp (mailto / `.txt`); gửi thật chỉ qua `mail_send.py` prepare → «Xác nhận gửi» → confirm.

## Action và tool

- Route từ khóa (thứ tự 50), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/student_requests/agent_tools.py`): `open_request_form` mở đúng thẻ
  mẫu mà route từ khóa mở (theo `template_id`, hoặc theo lời sinh viên). Tool không điền hộ và không gửi: email chỉ
  đi qua `mail_send.py` prepare → «Xác nhận gửi» → confirm.
- Tool `compose_message` (cũng chỉ khi bật `AGENT_MAIN_PATH`): email tự do không theo mẫu gửi bất kỳ ai (hỏi thầy
  cô, xin gặp, báo vắng, hỏi phòng ban, bạn bè, đơn vị ngoài Trường). Viết sẵn `subject` và `body` bằng tiếng Việt, lịch sự, ký tên sinh viên nếu «Về sinh
  viên» hay «Trí nhớ» có; không bịa MSSV, lớp hay địa chỉ. Chỉ điền `to` khi sinh viên tự nêu địa chỉ email đó;
  app bỏ mọi địa chỉ khác và để sinh viên tự gõ. Thẻ cho sửa rồi «Xem trước email»; thư chỉ gửi qua `mail_send.py`
  prepare-message → «Xác nhận gửi» → confirm, tới đúng một địa chỉ (ngoài `hust.edu.vn` thì có cảnh báo), không
  đính kèm.
  Đơn có mẫu thì dùng `open_request_form`, không dùng tool này.

## Tool MCP

Tool MCP cũ của app (server `student_requests`, `http://127.0.0.1:8000/mcp/student_requests`), không chạy thẳng script: `mcp__student_requests__list_request_templates`.

## Code

`app/skill_runtime/student_requests/` (app); việc của từng tệp ghi ở docstring đầu tệp.

---
id: academic-registration
name: Đăng ký học HUST
description: |
  Chọn lớp không trùng lịch từ thời khóa biểu và tự tích, gửi đăng ký/hủy lớp trên QLĐT, và thêm/xóa mã học phần rồi gửi ở trang Đăng ký học phần của ctt-sis, sau khi sinh viên chốt; sinh viên chỉ đăng nhập (và tích reCAPTCHA ở QLĐT).
  Dùng khi:
  - sinh viên nhờ app đăng ký lớp theo mã lớp (6 chữ số) cho chính mình, hoặc nhờ đăng ký học phần theo mã học phần (như IT1110) ở trang Đăng ký học phần của ctt-sis
  - nhờ hủy lớp đã đăng ký, hoặc hủy (xóa) học phần đã đăng ký trên ctt-sis
  - nhờ chọn các lớp không trùng lịch cho một danh sách học phần, theo thời khóa biểu của học kỳ được hỏi
  - dán hoặc chụp bảng lớp/thời khóa biểu của Trường để app chọn lớp và lập bản nháp đăng ký
  - trả lời app đang hỏi trong bản nháp đăng ký (chọn phương án số mấy, học kỳ nào)
  Không dùng khi:
  - hỏi quy định đăng ký: giới hạn tín chỉ, đăng ký muộn, rút học phần, lớp bị hủy, điều kiện tiên quyết → Hỏi đáp sinh viên
  - đưa lịch học vào lịch nhắc cá nhân (“nhắc mình đi học thứ 2”) → Lịch cá nhân
  - soạn đơn rút/hủy học phần gửi phòng ban → Soạn đơn và email
  - lưu môn đã học, điểm, tiên quyết của mình → Hồ sơ học tập cá nhân
actions:
- order: 30
  text: 'course_register: nhờ đăng ký hoặc hủy học phần theo mã học phần (trang Đăng ký học phần của ctt-sis); registration_operation=register/cancel. class_register: đăng ký hoặc hủy lớp; registration_operation=register/cancel. Chỉ dùng khi người dùng nhờ app đăng ký/hủy cho chính họ, kể cả khi không nói chữ “đăng ký” mà nêu mã: “cho em một suất học phần PH1110”, “giữ giúp mình lớp 742001”, “lấy giúp một chỗ lớp 742001” là đăng ký, không hỏi lại. Mã lớp (chỉ số, như 742001) → class_register. Mã học phần (chữ + số, như PH1110) → course_register, trừ khi người dùng nhờ chọn, xếp hay đăng ký lớp cho học phần đó (“đăng ký lớp cho IT1110”, “chọn giúp lớp IT1110, MI1114 không trùng lịch”, “xếp lớp MI1124 đừng học sáng thứ 7”): khi đó là class_register, registrations chỉ có course_code. Nhắc lịch đi học của một lớp vẫn là calendar_add; câu hỏi về quy định đăng ký (“sinh viên đăng ký vượt mức thì sao”) là advisory.'
---

# Đăng ký học HUST

Chọn lớp không trùng lịch từ thời khóa biểu và tự tích, gửi đăng ký/hủy lớp trên QLĐT, và thêm/xóa mã học phần rồi gửi ở trang Đăng ký học phần của ctt-sis, sau khi sinh viên chốt; sinh viên chỉ đăng nhập (và tích reCAPTCHA ở QLĐT).

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool». Tool `draft_*` chỉ lập nháp: sinh viên duyệt «Cho phép một lần» trên trang MCP, mỗi lần.

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__plan_classes` | `course_codes`, `semester`, `cohort`, `wishes` | Xếp lớp không trùng giờ từ TKB của trường |
| 2 | `mcp__mcp_servers__draft_registration` | `operation`, `kind`, `items`, `semester` | Nháp đăng ký/hủy lớp trên cổng QLĐT |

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
| `skills/academic_registration/scripts/api_tools.py` | `mcp__mcp_servers__plan_classes` |
| `skills/academic_registration/scripts/agent_tools.py` | `mcp__mcp_servers__draft_registration` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Mô hình hiểu ý định (hoặc vòng agent) trích action và dữ kiện; Python kiểm từng trường.
2. Skill soạn bản nháp và hiện bản xem trước; chưa ghi gì ra ngoài.
3. Sinh viên chọn «Cho phép một lần» hoặc «Từ chối và góp ý»; không có "luôn cho phép".
4. Kiểm lại dữ liệu ngay trước khi làm (lịch trùng, lớp còn chỗ, phiên đăng nhập…), rồi thực hiện.
5. Trả receipt; gửi lại cùng `request_id` không làm lại lần hai.
6. Đăng ký/hủy lớp chạy trên cổng QLĐT bằng Playwright trong cửa sổ của app; lớp bị hủy còn lịch thì soạn tiếp bản nháp gỡ lịch.
7. Đăng ký/hủy học phần (`course_register`) chạy ở trang Đăng ký học phần của ctt-sis
   (`https://ctt-sis.hust.edu.vn/Students/CoursesRegister.aspx`), trong một thẻ của cùng cửa sổ: kiểm kỳ đang mở trên
   trang (không bao giờ đổi ô «Học kỳ»), dòng báo ngoài đợt đăng ký, rồi nhập từng mã vào «Mã HP đăng ký» và bấm
   «Đăng ký» (hủy: tích dòng, bấm «Xóa các HP chọn»), cuối cùng bấm «Gửi đăng ký» và đọc lại bảng. «Gửi đăng ký» gửi
   cả bảng, nên nếu bảng có học phần ngoài bản nháp thì app dừng trước khi nhập gì, hiện bảng và hỏi duyệt lại (bảng
   đó nằm trong hash của bản nháp). Cột «TT đăng ký» và lời báo của trang được trả nguyên văn. Chưa đăng nhập ctt-sis thì
   cùng lượt chờ sinh viên đăng nhập (tối đa 90 giây, bấm Dừng được) rồi tự làm tiếp; xong hay lỗi đều đóng cửa sổ và
   báo trong chat.

## Action và tool

- Action `course_register` → `TaskAgent.registration`
- Action `class_register` → `TaskAgent.registration`
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/academic_registration/agent_tools.py`): `mcp__academic_registration__draft_registration` lập bản nháp
  đăng ký hoặc hủy lớp / học phần từ mã sinh viên nêu, rồi đi đúng `TaskAgent.registration` như yêu cầu gõ tay
  (kiểm mã, bảng lớp, trùng giờ, bản xem trước, «Cho phép một lần»). Tool không mở cổng QLĐT. Học phần vẫn chỉ là
  danh sách việc cần làm.
- Dùng code của skill: `study-profile`

## Tool MCP

Tool MCP cũ của app (server `academic_registration`, `http://127.0.0.1:8000/mcp/academic_registration`), không chạy thẳng script: `mcp__academic_registration__draft_registration`, `mcp__academic_registration__plan_classes`.

## Code

`app/skill_runtime/academic_registration/` (app), `mcp_servers/services/academic_registration/` (tool); việc của từng tệp ghi ở docstring đầu tệp.

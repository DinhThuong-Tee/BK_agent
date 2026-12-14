---
id: academic-registration
name: Đăng ký học HUST
description: |
  Chọn lớp không trùng lịch từ thời khóa biểu và tự tích, gửi đăng ký/hủy lớp trên QLĐT sau khi sinh viên chốt; sinh viên chỉ đăng nhập và tích reCAPTCHA. Với mã học phần (bước Đăng ký học phần) chỉ đưa hướng dẫn tự làm trên cổng, không tự đăng ký.
  Dùng khi:
  - sinh viên nhờ app đăng ký lớp theo mã lớp (6 chữ số) cho chính mình, hoặc nhờ đăng ký học phần theo mã học phần (như IT1110): với mã học phần app chỉ đưa hướng dẫn tự đăng ký trên QLĐT
  - nhờ hủy lớp đã đăng ký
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
  text: 'course_register: nhờ đăng ký học phần (bước Đăng ký học phần trên QLĐT) theo mã học phần; app chỉ đưa hướng dẫn tự làm trên cổng, không tự đăng ký. class_register: đăng ký hoặc hủy lớp; registration_operation=register/cancel. Chỉ dùng khi người dùng nhờ app đăng ký/hủy cho chính họ, kể cả khi không nói chữ “đăng ký” mà nêu mã: “cho em một suất học phần PH1110”, “giữ giúp mình lớp 742001”, “lấy giúp một chỗ lớp 742001” là đăng ký, không hỏi lại. Mã lớp (chỉ số, như 742001) → class_register. Mã học phần (chữ + số, như PH1110) → course_register, trừ khi người dùng nhờ chọn, xếp hay đăng ký lớp cho học phần đó (“đăng ký lớp cho IT1110”, “chọn giúp lớp IT1110, MI1114 không trùng lịch”, “xếp lớp MI1124 đừng học sáng thứ 7”): khi đó là class_register, registrations chỉ có course_code. Nhắc lịch đi học của một lớp vẫn là calendar_add; câu hỏi về quy định đăng ký (“sinh viên đăng ký vượt mức thì sao”) là advisory.'
---

# Đăng ký học HUST

Chọn lớp không trùng lịch từ thời khóa biểu và tự tích, gửi đăng ký/hủy lớp trên QLĐT sau khi sinh viên chốt; sinh viên chỉ đăng nhập và tích reCAPTCHA. Với mã học phần (bước Đăng ký học phần) chỉ đưa hướng dẫn tự làm trên cổng, không tự đăng ký.

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Mô hình hiểu ý định (hoặc vòng agent) trích action và dữ kiện; Python kiểm từng trường.
2. Skill soạn bản nháp và hiện bản xem trước; chưa ghi gì ra ngoài.
3. Sinh viên chọn «Cho phép một lần» hoặc «Từ chối và góp ý»; không có "luôn cho phép".
4. Kiểm lại dữ liệu ngay trước khi làm (lịch trùng, lớp còn chỗ, phiên đăng nhập…), rồi thực hiện.
5. Trả receipt; gửi lại cùng `request_id` không làm lại lần hai.
6. Đăng ký/hủy chạy trên cổng QLĐT bằng Playwright trong cửa sổ của app; lớp bị hủy còn lịch thì soạn tiếp bản nháp gỡ lịch.

## Action và tool

- Action `course_register` → `TaskAgent.registration`
- Action `class_register` → `TaskAgent.registration`
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `scripts/agent_tools.py`): `mcp__academic_registration__draft_registration` lập bản nháp
  đăng ký hoặc hủy lớp / học phần từ mã sinh viên nêu, rồi đi đúng `TaskAgent.registration` như yêu cầu gõ tay
  (kiểm mã, bảng lớp, trùng giờ, bản xem trước, «Cho phép một lần»). Tool không mở cổng QLĐT. Học phần vẫn chỉ là
  danh sách việc cần làm.
- Dùng code của skill: `study-profile`

## Tool MCP

Code dùng lại được của skill này là tool MCP của server `academic_registration` (`mcp_servers/academic_registration/`, `http://127.0.0.1:8000/mcp/academic_registration`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__academic_registration__draft_registration`: Đăng ký hoặc hủy lớp trên cổng QLĐT cho chính sinh viên. **Ghi:** lập bản nháp rồi chờ sinh viên bấm «Cho phép một lần» trên trang MCP; sau đó sinh viên đăng nhập, tích reCAPTCHA và bấm «Tiếp tục» ở đó.
- `mcp__academic_registration__plan_classes`: Xếp lớp không trùng lịch cho một danh sách học phần từ file thời khóa biểu của kỳ (data/tkb/): tối đa 3 phương án khác nhau, bỏ lớp đã đủ chỗ, ưu tiên lớp ghi đúng khóa, theo nguyện vọng giờ học.

## Code (`scripts/`)

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `class_table.py`
- `qldt_portal.py`
- `skill.py`
- `task_registration.py`
- `timetable.py`

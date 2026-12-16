---
id: personal-calendar
name: Lịch cá nhân
description: |
  Tạo, đọc, sửa, xóa và nhắc lịch cá nhân ngay trong chat; yêu cầu xác nhận trước khi lưu.
  Dùng khi:
  - tạo lịch hoặc lời nhắc của chính sinh viên: “nhắc tôi…”, “báo mình…”, “đừng để mình quên…”, “đặt lịch…”, kể cả cách nói tự nhiên không có chữ “lịch”
  - lịch một lần (có ngày, giờ, có thể có giờ kết thúc, địa điểm) hoặc lặp hàng tuần (thứ trong tuần, đến ngày nào)
  - chỉnh số phút nhắc trước, nhắc đúng giờ
  - đọc lịch đã hẹn theo ngày, tuần hoặc theo tên sự kiện
  - sửa lịch vừa tạo hoặc một mục trong danh sách vừa đọc (dời giờ, đổi ngày, đổi tên)
  - xóa một lịch, một buổi của lịch lặp, cả chuỗi hoặc tất cả lịch trong một khoảng được nêu
  - đưa thời khóa biểu (lịch học các lớp) vào lịch nhắc
  - kênh nhắc: không nêu kênh thì app nhắc qua Telegram và cả Google Calendar nếu đã kết nối; chỉ điền calendar_provider khi người dùng nói rõ Telegram hoặc Google
  Không dùng khi:
  - hỏi mốc chung của Trường (lịch thi, hạn đăng ký, hạn nộp học phí, lịch năm học) → Hỏi đáp sinh viên
  - tìm giờ trống rồi xếp lịch, hay chuỗi nhiều bước dựa trên lịch thật → Tác vụ sinh viên (agent_run)
  - kết nối hoặc ngắt Google Calendar/Telegram (chat mở thẻ quản lý kết nối) → Kết nối dịch vụ
  - đăng ký lớp trên cổng trường (dù có nhắc “lịch học”) → Đăng ký học HUST
actions:
- order: 20
  text: 'calendar_add: tạo lịch và nhắc. calendar_update: sửa lịch Telegram đã lưu. calendar_list: đọc các lịch đã hẹn. calendar_delete: xóa lịch. Hỏi mốc chung của Trường (lịch thi, hạn đăng ký, lịch năm học) là advisory, không phải calendar_list.'
- order: 21
  text: Với calendar_list hoặc calendar_delete, query chỉ chứa tên hay từ khóa của sự kiện mà người dùng muốn tìm. Nếu đọc toàn bộ lịch theo ngày hoặc tuần mà không nêu tên sự kiện, để query rỗng; “lịch cá nhân”, “của tôi” và khoảng thời gian không phải tên sự kiện.
---

# Lịch cá nhân

Tạo, đọc, sửa, xóa và nhắc lịch cá nhân ngay trong chat; yêu cầu xác nhận trước khi lưu.

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Mô hình hiểu ý định (hoặc vòng agent) trích action và dữ kiện; Python kiểm từng trường.
2. Skill soạn bản nháp và hiện bản xem trước; chưa ghi gì ra ngoài.
3. Sinh viên chọn «Cho phép một lần» hoặc «Từ chối và góp ý»; không có "luôn cho phép".
4. Kiểm lại dữ liệu ngay trước khi làm (lịch trùng, lớp còn chỗ, phiên đăng nhập…), rồi thực hiện.
5. Trả receipt; gửi lại cùng `request_id` không làm lại lần hai.

## Action và tool

- Lời nhắc Telegram (`telegram_calendar.reminder_text`): tên, giờ bắt đầu, với buổi học thêm «tuần N năm học …»,
  địa điểm kèm «(tầng N)» khi mã phòng có số phòng (D3-5-301 → tầng 3), rồi ghi chú
- Tệp lịch học `.ics` (`ics_export.py`, `GET /v1/calendar/classes.ics`, chỉ từ app trên máy này): các lớp đã lưu,
  mỗi lớp một chuỗi hàng tuần với EXDATE như bản sao Google; mở bằng câu «xuất / tải lịch học» (tool `export_class_calendar` / route từ khóa của skill Tra cứu thời khóa biểu). Chỉ
  tạo tệp để sinh viên tự lưu, không gửi hay ghi lên đâu
- Action `calendar_add` → `TaskAgent.calendar`
- Action `calendar_update` → `TaskAgent.calendar`
  (với `query` = `task_calendar.CLASS_REFRESH` thì chuyển sang `refresh_classes_from_file` của timetable-lookup,
  tool `draft_timetable_file_refresh`; sửa lịch lớp theo cách khác vẫn bị từ chối)
- Action `calendar_list` → `TaskAgent.calendar_list`
- Action `calendar_delete` → `TaskAgent.calendar` (lịch trên máy; Google đã kết nối thì cùng bản nháp xóa luôn các lịch
  cùng tên chỉ có trên Google, một lần «chốt» cho cả hai; trên máy không có thì tìm trên Google)
- Action `calendar_mirror` → `TaskAgent.calendar_mirror` (từ tool `mcp__personal_calendar__draft_google_copy`, hoặc khi sinh viên gõ “đưa lịch
  số N / tất cả lịch cũ lên Google”: `mirror_request` đổi lượt đó thành action này; luôn qua card «Cho phép một lần»)
- Tool của vòng agent (`app/skill_runtime/personal_calendar/agent_tools.py`):
  - `mcp__personal_calendar__read_schedule`: đọc lịch đã lưu trên máy, và luôn đọc thêm Google khi đã kết nối (kể cả
    `scope=local`; lúc đó Google lỗi thì trả lịch trên máy kèm ghi chú). Với `scope=all`, Google không đọc được thì báo lại để
    đọc chỉ trên máy hoặc hỏi sinh viên kết nối lại, không bao giờ coi Google là rảnh;
  - `mcp__personal_calendar__find_free_slots`: tính giờ trống bằng code (tối đa 24 khung, chia đều các ngày), mỗi khung có `slot_id`;
  - `draft_calendar`: lập một bản nháp từ các `slot_id` vừa tính (không nhận giờ tự đặt), đọc lại lịch ngay trước
    khi hiện, rồi kết thúc lượt ở card «Cho phép một lần». Tool này không lưu lịch hay gửi nhắc;
  - `mcp__personal_calendar__draft_calendar_change` (chỉ khi bật `AGENT_MAIN_PATH`): thêm, sửa hoặc xóa lịch theo đúng ngày giờ sinh viên
    nói, với các trường mà mô hình hiểu ý định điền cho cùng yêu cầu; `TaskAgent.calendar` tìm lịch, kiểm tra và
    hiện card «Cho phép một lần» như yêu cầu gõ tay.
  - `mcp__personal_calendar__reminder_channels` (chỉ khi bật `AGENT_MAIN_PATH`): Google Calendar và Telegram đã kết nối chưa, và lịch nhắc
    sắp tới nào đã có trên Google, nào chỉ nhắc qua Telegram. Dùng để trả lời "sao không nhắc qua Google", "đã kết
    nối chưa"; không mở thẻ Kết nối cho câu hỏi.
  - `mcp__personal_calendar__draft_google_copy` (chỉ khi bật `AGENT_MAIN_PATH`): bản nháp đưa lịch nhắc chỉ ở Telegram lên Google Calendar
    (action `calendar_mirror` → `TaskAgent.calendar_mirror`, card «Cho phép một lần»).
- Lịch mới không nêu kênh: Google đã kết nối thì nhắc qua Telegram và thêm vào Google Calendar; Google đã thiết lập
  nhưng chưa đăng nhập (hoặc phiên đã hết) thì chỉ Telegram, bản xem trước nói rõ, và đăng nhập Google rồi “tiếp tục”
  trước khi chốt thì bản nháp thêm cả Google. Lịch đã lưu chỉ ở Telegram thì dùng `mcp__personal_calendar__draft_google_copy`; “tiếp tục”
  sau khi đăng nhập Google mà không có việc đang chờ thì app đề nghị đưa lịch vừa lưu lên Google một lần.
- Lớp vừa đăng ký đưa vào lịch («đưa các lớp vừa đăng ký vào lịch»): mỗi buổi học trong tuần là một chuỗi lặp theo
  tuần học của thời khóa biểu (tuần năm học, `config/school_calendar.yaml`): bắt đầu ở buổi sắp tới, dừng ở buổi
  cuối, không nhắc tuần không học (tuần thi giữa kỳ, Tết) và ngày nghỉ lễ, cả trên Google. Cả thời khóa biểu là một
  bản nháp, một card; bản xem trước ghi tuần học, buổi đầu/cuối kèm «tuần N» và các buổi không nhắc. Năm học chưa có
  trong tệp thì hỏi ngày dừng lặp như mọi lịch lặp.
- Dùng code của skill: `connections`, `study-profile`

## Tool MCP

Code dùng lại được của skill này là tool MCP của server `personal_calendar` (`mcp_servers/personal_calendar/`, `http://127.0.0.1:8000/mcp/personal_calendar`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__personal_calendar__draft_calendar_change`: Thêm (add), sửa (update) hoặc xóa (delete) lịch của sinh viên trên máy (nhắc qua Telegram, và Google Calendar nếu đã kết nối), theo đúng ngày giờ sinh viên đã nói. **Ghi:** lập bản nháp rồi chờ sinh viên bấm «Cho phép một lần» trên trang MCP.
- `mcp__personal_calendar__draft_google_copy`: Đưa lịch nhắc đã lưu trên máy (chỉ nhắc qua Telegram) lên Google Calendar; query = tên lịch, rỗng = mọi lịch nhắc sắp tới chưa có trên Google. **Ghi:** lập bản nháp rồi chờ sinh viên bấm «Cho phép một lần» trên trang MCP.
- `mcp__personal_calendar__export_ics`: Xuất các buổi học đã lưu trong lịch của sinh viên thành tệp iCalendar (.ics) để nhập vào Google Calendar, Outlook hay lịch điện thoại.
- `mcp__personal_calendar__find_free_slots`: Tính giờ trống từ dữ liệu thật, trả slot_id.
- `mcp__personal_calendar__read_schedule`: Đọc lịch trường/cá nhân đã lưu; scope=all đọc thêm Google nếu đã kết nối.
- `mcp__personal_calendar__reminder_channels`: Đọc Google Calendar và Telegram đã kết nối chưa, và lịch nhắc sắp tới nào đã có trên Google, nào chỉ nhắc qua Telegram (lịch lưu lúc Google chưa kết nối chỉ ở Telegram).

## Code (`app/skill_runtime/personal_calendar/`)

Server MCP `mcp_servers` (cổng 8001) có cùng sáu tool, tên `mcp__mcp_servers__<tool>`, chuyển về app
(`docs/mcp_server_plan.md` bước 4d). `models.py` và phần dựng tệp `.ics` nằm ở `mcp_servers/services/personal_calendar/`.

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_data.py`
- `agent_tools.py`
- `calendar_preview.py`
- `class_events.py`
- `google_mirror.py`
- `ics_export.py`
- `skill.py`
- `task_calendar.py`
- `telegram_calendar.py`
- `telegram_routes.py`

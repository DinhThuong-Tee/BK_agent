---
id: timetable-lookup
name: Tra cứu thời khóa biểu
description: |
  Tra một lớp hay các lớp của một học phần trong file thời khóa biểu của kỳ (data/tkb): thứ, giờ, tuần, phòng, trạng thái. Chỉ đọc.
  Dùng khi:
  - tra một lớp hay các lớp của một học phần trong thời khóa biểu: phòng, thứ, giờ, tuần, trạng thái, không nhờ đăng ký
  Không dùng khi:
  - nhờ đăng ký, hủy hay chọn lớp không trùng → Đăng ký học HUST
  - nhắc đi học → Lịch cá nhân
---

# Tra cứu thời khóa biểu

Tra một lớp hay các lớp của một học phần trong file thời khóa biểu của kỳ (data/tkb): thứ, giờ, tuần, phòng, trạng thái. Chỉ đọc.

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi». Skill này chạy bằng route từ khóa hoặc tool của vòng agent, mô hình hiểu ý định không chọn nó, nên đoạn này chưa vào prompt hiểu ý định.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Chạy bằng route từ khóa hoặc tool của vòng agent, không qua mô hình hiểu ý định.
2. Đọc tệp thời khóa biểu đã tải về và trả bảng lớp tìm được.
3. Cột Tuần là tuần năm học; khi năm học có trong `config/school_calendar.yaml`, câu trả lời nói hôm nay là tuần
   mấy và ghi ngày buổi đầu, buổi cuối của mỗi buổi học. Cột Giờ ghi giờ thật của các tiết (bảng khung giờ CTT).
4. Không có mã lớp hay mã học phần mà có ngày hoặc tuần («hôm nay học gì», «mai», «tuần này | tuần sau | tuần N»,
   «24/11»): đọc các buổi học đã lưu trên máy (TKB đã ghi nhận, lớp đã đưa vào lịch; `saved_days`), không đọc
   file TKB. Câu trả lời ghi tuần năm học, ngày lễ trong khoảng đó và cảnh báo hai lớp liền nhau không kịp đi bộ
   (skill Chỉ đường, `mcp_servers/services/wayfinding/transfers.py`). Lịch cá nhân khác không hiện ở đây.
5. «Xuất / tải lịch học» (hoặc «ics», «tải file»; tool `export_class_calendar`): nút «Tải tệp lịch học (.ics)» (action `file_download`) tới
   `GET /v1/calendar/classes.ics` của skill Lịch cá nhân; trang hỏi nơi lưu, app không gửi tệp đi đâu.
6. Thời khóa biểu trên QLĐT (`app/skill_runtime/timetable_lookup/portal_timetable.py`): thời khóa biểu của chính sinh viên trên QLĐT (trang
   «Thời khoá biểu», `/students/learn/timetable`), đọc trong cửa sổ Chrome của app (`qldt_portal._my_timetable`, tab
   riêng, chỉ đọc). Chưa đăng nhập thì app đưa cửa sổ lên trước và chờ tối đa 2 phút, đăng nhập xong thì tự đọc tiếp;
   Dừng cắt lúc chờ. Câu trả lời là bảng lớp (thứ, giờ, tuần, phòng), các thay đổi QLĐT ghi cho buổi sắp tới, và lời
   mời đưa vào lịch. Không tự đưa gì vào lịch; không giữ tên giảng viên, số buổi vắng hay mã lớp trực tuyến.
7. Chỉ khi sinh viên yêu cầu («đưa thời khóa biểu vào lịch»): bản nháp `calendar_add` các lớp
   vừa đọc (giữ trong bộ nhớ của app 30 phút, quá hạn thì đọc lại cổng), dựng bằng đường «đưa lớp vào lịch»
   (`task_registration.registered_class_events`), qua thẻ «Cho phép một lần». Lớp đã có trong lịch (cùng mã lớp), lớp
   không có lịch cố định (đồ án) và lớp có tuần học không đọc được không vào nháp. Buổi mà phần «Thay đổi:» ghi
   «Buổi học ngày dd-mm-yyyy, từ HH:MM … nghỉ» không có nhắc: ngày đó ghi vào ghi chú lịch «Nghỉ theo QLĐT: …» và
   bị bỏ khỏi chuỗi lặp (EXDATE, như ngày lễ); bản nháp ghi «dd/mm (nghỉ theo QLĐT)». Dòng có cả đổi phòng, đổi
   giờ, chuyển hay học bù chưa được đọc, chỉ hiện trong câu trả lời.
8. Cập nhật lịch học theo QLĐT (`app/skill_runtime/timetable_lookup/task_refresh.py`, như bản nháp sửa theo file nhưng nguồn là QLĐT): luôn đọc lại cổng,
   rồi lập bản nháp sửa phòng, giờ, tuần học và thêm các buổi QLĐT mới ghi «nghỉ» (không nhắc) cho lịch nhắc của lớp
   đã có trong lịch; giữ ID, tên, phút nhắc và bản sao Google. Lưu chỉ sau «Cho phép một lần». Lớp không còn trên
   QLĐT chỉ được nêu (gợi ý xóa), không tự xóa; lớp QLĐT không ghi lịch cố định thì không sửa. Lưu ý: lập bản nháp
   sửa theo file sau đó thì ghi chú «Nghỉ theo QLĐT» của lớp bị dựng lại theo file và mất.

## Action và tool

- Đối chiếu (`compare`): so các lớp đã
  lưu còn buổi từ hôm nay (có mã lớp) với file TKB của kỳ trong `data/tkb`, báo đổi giờ, phòng, tuần học, trạng thái
  hủy, lớp không còn trong file và buổi file có thêm. Chỉ đọc, không sửa lịch: sửa thì qua tác vụ lịch (bản nháp →
  «Cho phép một lần»)
- Bản nháp sửa theo file (`app/skill_runtime/timetable_lookup/task_refresh.py`, tool `draft_timetable_file_refresh`, TaskAgent `calendar_update`
  không gọi mô hình): bản nháp sửa phòng,
  giờ và tuần học của các lịch nhắc Telegram của lớp (còn buổi, có mã lớp) theo file TKB, dựng lại bằng đúng đường «đưa
  lớp vào lịch»; giữ ID, tên, phút nhắc và bản sao Google. Lưu chỉ sau «Cho phép một lần» (danh sách nằm trong hash
  xác nhận, khóa `class_refresh`); lịch đã đổi sau khi lập nháp thì bỏ qua. Lớp hủy/không còn trong file, lớp khác số
  buổi và lớp chỉ trong hồ sơ học tập không vào nháp
- Tự báo (hook `turn_notices`, `app/skill_runtime/timetable_lookup/task_compare.py`): khi file TKB mới nhất trong `data/tkb` đổi (tên, thời điểm
  sửa, kích thước), lượt chat kế tiếp ở bất kỳ cuộc trò chuyện nào chạy phần đối chiếu và báo một lần các lớp đã lưu
  lệch với file (tối đa 8 dòng, rồi «xem lại: nhắn “đối chiếu lịch học”»). Dấu file đã xét lưu ở
  `data/timetable-compare-seen.json`; file khớp hay chưa lưu lớp nào thì im lặng
- Route từ khóa (thứ tự 55, `app/skill_runtime/timetable_lookup/routing.py`), chạy trước mô hình hiểu ý định: câu có mốc ngày/tuần và ý hỏi lịch
  học («hôm nay học gì», «tuần 12 học những môn gì», «lịch học tuần này») chạy `saved_days`; «xuất / tải lịch học»
  ra nút tải `.ics`; «đối chiếu / so sánh / kiểm tra lịch học», «lịch học có bị đổi phòng / lớp nào bị hủy trong
  tkb mới» chạy phần đối chiếu (câu sửa «đổi phòng lịch học … thành …» không khớp). Câu tạo, sửa, xóa, nhắc, đưa lịch lên Google, «trong lịch của mình», lịch thi, học kỳ và tư
  vấn chọn môn không khớp. Ca có nhãn `timetable` trong `evals/routing/keyword_cases.jsonl`
- Tool chỉ đọc của vòng agent: `mcp__timetable_lookup__read_timetable(query)`, tra file TKB của kỳ; `mcp__timetable_lookup__read_portal_timetable()`, đọc
  thời khóa biểu trên QLĐT, chỉ chờ đăng nhập 60 giây (một lượt agent có 120 giây). Tool lập nháp
  `mcp__timetable_lookup__draft_portal_timetable_calendar(codes)`: chỉ gọi khi sinh viên yêu cầu đưa các lớp vào lịch, sau
  `mcp__timetable_lookup__read_portal_timetable`; `mcp__timetable_lookup__draft_portal_timetable_refresh()`: chỉ khi sinh viên yêu cầu cập nhật lịch học đã lưu
  theo QLĐT, sau `mcp__timetable_lookup__read_portal_timetable`; `draft_timetable_file_refresh()`: chỉ khi sinh viên yêu cầu
  sửa lịch học đã lưu theo file TKB của kỳ. Lượt dừng ở thẻ «Cho phép một lần». `export_class_calendar()`: nút tải
  tệp `.ics` các lớp đã lưu (chỉ tạo tệp trên máy, không có thẻ duyệt). Các tool
  này chỉ có khi bật `AGENT_MAIN_PATH`
  (docs/agent_main_path_plan.md)
- Dùng code của skill: `academic-registration`, `wayfinding` (lịch học đã lưu, đường đi bộ giữa hai lớp),
  `personal-calendar` (tệp `.ics`, lớp đã có trong lịch)

## Tool MCP

Code đọc dùng lại được của skill này là tool MCP của server `timetable_lookup` (`mcp_servers/timetable_lookup/`, `http://127.0.0.1:8000/mcp/timetable_lookup`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__timetable_lookup__draft_portal_timetable_calendar`: Đưa các lớp trong thời khóa biểu QLĐT vào lịch cá nhân (lịch nhắc hằng tuần), sau `mcp__timetable_lookup__read_portal_timetable`. **Ghi:** lập bản nháp rồi chờ sinh viên bấm «Cho phép một lần» trên trang MCP.
- `mcp__timetable_lookup__draft_portal_timetable_refresh`: Sửa lịch học đã lưu theo thời khóa biểu QLĐT (phòng, giờ, tuần học, buổi nghỉ), sau `mcp__timetable_lookup__read_portal_timetable`. **Ghi:** lập bản nháp rồi chờ sinh viên bấm «Cho phép một lần» trên trang MCP.
- `mcp__timetable_lookup__classes_on`: Các buổi học trong một ngày hay một tuần từ lịch đã lưu trên máy (như «hôm nay học gì», «tuần sau học gì»): giờ, phòng, ngày nghỉ, chỗ chuyển lớp không kịp đi bộ.
- `mcp__timetable_lookup__compare_timetable`: So các lớp đã lưu trên máy với file TKB của kỳ: lớp nào đổi giờ, phòng, tuần học hay bị hủy.
- `mcp__timetable_lookup__read_portal_timetable`: Đọc thời khóa biểu của chính sinh viên trên cổng QLĐT trong cửa sổ Chrome của app; chưa đăng nhập thì app chờ sinh viên đăng nhập trong cửa sổ đó.
- `mcp__timetable_lookup__read_timetable`: Tra thời khóa biểu của Trường từ file TKB đã tải: giờ, phòng, tuần học của lớp.

## Code

Logic tra TKB (`lookup.py`), lịch học đã lưu theo ngày/tuần (`saved_days.py`) và đối chiếu với file TKB
(`compare.py`) nằm ở `mcp_servers/services/timetable_lookup/` (chuyển khỏi skill ngày 2026-12-16,
`docs/mcp_server_plan.md` bước 4b). Server MCP mới `mcp_servers` (`http://127.0.0.1:8001/mcp`) có cùng sáu tool này: `mcp__mcp_servers__read_timetable`, `mcp__mcp_servers__classes_on`, `mcp__mcp_servers__compare_timetable` (chạy trong tiến trình server, chỉ đọc), `mcp__mcp_servers__read_portal_timetable` (chuyển về app, cần app đang chạy), `mcp__mcp_servers__draft_portal_timetable_calendar` và `mcp__mcp_servers__draft_portal_timetable_refresh` (chuyển về app: bản nháp chờ «Cho phép một lần» trên trang MCP; chỉ chạy khi server `timetable_lookup` bật «Cho agent ngoài gọi», tắt thì PERMISSION_DENIED). Vòng agent của app vẫn gọi tên cũ ở trên cho tới bước 4h; `api_tools.py` đã deprecated.

`app/skill_runtime/timetable_lookup/` chỉ còn phần app chạy (việc của từng tệp ghi ở docstring đầu tệp), sẽ chuyển ra khỏi skill ở đợt 4g:

- `agent_tools.py`
- `api_tools.py` (deprecated)
- `portal_timetable.py`
- `routing.py`
- `task_compare.py`
- `task_refresh.py`
- `skill.py`

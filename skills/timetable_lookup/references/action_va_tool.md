# Chi tiết action và tool: Tra cứu thời khóa biểu

Phần chi tiết của mục «Action và tool» trong `SKILL.md`, chuyển sang đây để `SKILL.md` dưới giới hạn 8000 ký tự của
`skill_view` (RISKS.md B4). Nội dung giữ nguyên văn.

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

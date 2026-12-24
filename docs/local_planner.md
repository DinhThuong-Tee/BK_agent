# Lịch cá nhân trong chat

Mọi thao tác lịch cá nhân đều làm trong cuộc trò chuyện tại `/`. Đường dẫn `/planner` cũ chỉ chuyển hướng về chat.

Ví dụ yêu cầu:

- “Thêm lịch học nhóm ngày mai từ 18h đến 20h.”
- “Đọc lịch cá nhân tuần này.” Danh sách gồm lịch lưu trên máy, cộng thêm thời khóa biểu trong hồ sơ học tập (ghi nguồn “hồ sơ học tập”). Lịch đã đồng bộ Google được ghi nguồn “đã đồng bộ Google”.
- “Dời lịch học nhóm sang 20h.” hoặc “Sửa lịch số 2 sang 14h.” Sửa theo số thì giữ nguyên các trường khác. Khi dời giờ, thời lượng được giữ nguyên.
- “Xóa lịch học nhóm ngày mai.” Với lịch lặp, mặc định chỉ xóa buổi được chọn. Nhắn “xóa cả chuỗi” để xóa toàn bộ chuỗi và mọi lời nhắc còn lại của nó.

BK-Copilot phân tích câu lệnh và hỏi thêm khi thiếu ngày, giờ hoặc chưa rõ lịch cần sửa. Trước khi lưu, app trình bày bản xem trước. Bản xem trước chỉ gồm lịch mới và các lịch đã lưu trùng ngày với nó (với lịch lặp: trong 2 tuần đầu); các lịch khác được ẩn và có ghi số lượng.

Lịch cá nhân luôn lưu trên máy (`data/telegram-calendar.sqlite3`; tên tệp giữ từ bản cũ). Google Calendar là nơi nhắc duy nhất: đã kết nối thì lịch mới được gửi thêm lên Google, chưa kết nối thì bản xem trước báo rõ là sẽ không có nhắc.

API `/v1/planner/*` (planner SQLite, xuất `.ics`, OCR riêng) và `POST /v1/google/sync` đã được gỡ ngày 2026-11-16. Không giao diện nào còn gọi các API này, và `data/planner.sqlite3` trống. File dữ liệu cũ được giữ nguyên, không xóa. Mô hình sự kiện (`Lesson`) và cú pháp nhập `ngày | giờ bắt đầu | giờ kết thúc | nội dung [| phòng]` dùng khi mô hình AI không phản hồi nằm ở `mcp_servers/services/personal_calendar/models.py`.

Xem [hướng dẫn sử dụng chat](chat_agent.md) và [Google Calendar](google_calendar.md).

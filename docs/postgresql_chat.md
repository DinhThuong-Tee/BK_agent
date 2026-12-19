# Lưu hội thoại BK-Copilot bằng PostgreSQL

Ứng dụng cá nhân không cần tài khoản đăng nhập riêng. Khi `CHAT_DATABASE_URL`
được cấu hình, các dữ liệu sau được lưu trong PostgreSQL thay cho SQLite
`data/chat.sqlite3`:

| Bảng | Nội dung |
|---|---|
| `chat_sessions` | trạng thái tác vụ của từng phiên chat (bản nháp đang chờ, lịch vừa đọc, …) |
| `chat_receipts` | request receipt để gửi lại một yêu cầu không bị chạy hai lần (kèm câu trả lời và thời điểm nhận `created_at`); tự xóa sau 30 ngày |
| `chat_messages` | toàn bộ lượt hỏi–đáp |
| `chat_attachments` | nội dung đã đọc từ tệp đính kèm/ảnh (OCR), hết hạn sau 1 giờ |
| `chat_labels` | tên do sinh viên đặt và thời điểm ghim của cuộc trò chuyện (migration `0005_chat_labels.sql`); xóa cùng cuộc trò chuyện |
| `study_projects`, `study_documents`, `study_sessions` | dự án học tập, văn bản tài liệu của dự án và phiên chat thuộc dự án |

Bảng `chat_hust_attempts` được tạo nhưng hiện không có code nào ghi vào; trạng
thái thao tác trên cổng HUST **không** được lưu ở đây.
Không cấu hình biến này thì ứng dụng tiếp tục dùng SQLite `data/chat.sqlite3`.
Skill, lịch cá nhân và dữ liệu GraphRAG vẫn dùng nơi lưu trữ hiện tại.

**Dữ liệu lưu dạng rõ, không mã hóa.** Lịch sử chat, nội dung OCR giấy tờ và tài
liệu dự án nằm nguyên văn trong database (cả SQLite lẫn PostgreSQL). Bất kỳ tiến
trình nào đọc được file `data/chat.sqlite3`, database PostgreSQL hoặc bản sao lưu
của chúng đều đọc được các thông tin cá nhân này. Có thể xóa từng cuộc trò chuyện
(mục *Xóa một cuộc trò chuyện* bên dưới); chưa có nút xóa toàn bộ lịch sử, và lịch
sử hội thoại không tự hết hạn.

## Xóa một cuộc trò chuyện

Ở thanh bên trái (rê chuột vào một cuộc trò chuyện, bấm biểu tượng thùng rác) hoặc
trong hộp **Tìm kiếm** (Ctrl+K), bấm **Xóa cuộc trò chuyện** rồi xác nhận. Ứng dụng
gọi `DELETE /v1/chat/sessions/{session_id}` (thêm `?project_id=…` với cuộc trò
chuyện của dự án) và xóa hẳn, không khôi phục được:

- mọi tin nhắn (`chat_messages` / SQLite `chat_messages`);
- trạng thái tác vụ (`chat_sessions` / SQLite `sessions`), kể cả bản nháp đang chờ;
- request receipt (`chat_receipts` / SQLite `receipts`);
- nội dung đã đọc từ tệp đính kèm/ảnh (`chat_attachments` / SQLite `attachments`).

Với cuộc trò chuyện thuộc dự án, chỉ liên kết trong `study_sessions` bị xóa; **dự
án và tài liệu của dự án vẫn giữ nguyên** (tài liệu đã thêm vào dự án qua chat
cũng vẫn còn). Nếu cuộc trò chuyện đang chờ câu trả lời, server trả 409: xóa sau
khi có câu trả lời. Nếu xóa đúng cuộc trò chuyện đang mở, giao diện chuyển sang
một cuộc trò chuyện mới. Bản sao lưu database cũ vẫn còn dữ liệu đã xóa.

## Receipt tự xóa sau 30 ngày

Receipt chỉ dùng để chống chạy lặp một yêu cầu khi trình duyệt gửi lại cùng
`request_id` (tải lại trang, bấm **Thử lại**). Mỗi receipt ghi thời điểm nhận
(`created_at`); receipt cũ hơn 30 ngày bị xóa tự động khi có yêu cầu mới, tối đa
một lần mỗi giờ cho mỗi tiến trình. Receipt của chính yêu cầu đang được nhận không
bao giờ bị xóa trong lần dọn đó. Cột `created_at` được thêm không phá dữ liệu cũ:
PostgreSQL qua migration `0004_receipt_created_at.sql`, SQLite bằng `ALTER TABLE`
khi mở file lần đầu; receipt có sẵn được tính từ lúc nâng cấp nên còn giữ thêm 30
ngày.

## Danh sách cuộc trò chuyện theo trang

`GET /v1/chat/sessions` trả từng trang, mới hoạt động gần nhất trước:
`limit` (mặc định 50, tối đa 200) và `offset` (mặc định 0). Kết quả có thêm
`has_more` và `next_offset` (gửi lại làm `offset` để lấy trang sau; `null` ở trang
cuối). Thanh bên và hộp tìm kiếm có nút **Xem thêm** để tải trang tiếp theo; hộp
tìm kiếm chỉ lọc trong các trang đã tải.

## 1. Tạo role và database

Cài PostgreSQL trên máy, mở **SQL Shell (psql)** hoặc Query Tool của pgAdmin,
kết nối bằng tài khoản quản trị `postgres`, rồi chạy (thay mật khẩu mẫu):

```sql
CREATE ROLE bk_copilot LOGIN PASSWORD 'thay-bang-mat-khau-manh';
CREATE DATABASE bk_copilot OWNER bk_copilot ENCODING 'UTF8';
```

Nếu dùng pgAdmin, câu `CREATE DATABASE` cần chạy ngoài transaction. Tài khoản
`bk_copilot` chỉ là tài khoản kết nối database của ứng dụng, không phải tài
khoản đăng nhập giao diện. Không dùng tài khoản quản trị `postgres` cho ứng dụng.

## 2. Cấu hình và cài driver

Từ thư mục gốc dự án, cài các dependency trong `requirements.txt`:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
```

Trong `.env` (không commit), thêm hoặc sửa:

```dotenv
CHAT_DATABASE_URL=postgresql://bk_copilot:thay-bang-mat-khau-manh@localhost:5432/bk_copilot
```

Nếu mật khẩu có ký tự đặc biệt như `@`, `:` hoặc `/`, cần URL-encode phần mật
khẩu trong URL. Khởi động lại ứng dụng để nạp `.env` mới.

## 3. Kiểm tra

Mở psql với database vừa tạo, xác nhận kết nối:

```powershell
psql -h localhost -U bk_copilot -d bk_copilot
```

Gửi một câu hỏi mới trong giao diện BK-Copilot. Lần kết nối đầu tiên, ứng dụng
chạy các migration trong `app/db/migrations` (ghi lại ở bảng `schema_migrations`,
có khóa để hai request đầu không tạo bảng cùng lúc). Các bảng ở bảng trên nằm
trong `0003_runtime_tables.sql` (`0004_receipt_created_at.sql` thêm cột thời điểm
cho `chat_receipts`); `0001`/`0002` là lược đồ dự kiến, tạo bảng nhưng chưa có
code nào dùng. Trong psql có thể kiểm tra:

```sql
SELECT session, role, text, created_at FROM chat_messages ORDER BY id DESC LIMIT 10;
```

Giao diện lấy lại lịch sử của phiên chat hiện tại từ server khi tải lại trang.
Danh sách các phiên đã lưu xuất hiện ở thanh bên trái và có thể bấm để mở lại.
Phiên hiện tại được nhận diện bằng ID lưu trong trình duyệt. Bấm **Cuộc trò
chuyện mới** sẽ tạo ID mới; các phiên cũ vẫn nằm trong database và trong danh
sách bên trái cho tới khi bị xóa.

Nếu trước đây đã dùng SQLite, dữ liệu cũ **không tự chuyển** sang PostgreSQL;
file SQLite vẫn được giữ nguyên. Sao lưu database PostgreSQL và `.env` theo nhu
cầu; lịch sử hội thoại có thể chứa thông tin cá nhân. Không mở PostgreSQL ra
Internet nếu chỉ dùng ứng dụng trên máy cá nhân.

# Ra lệnh ngay trong cuộc chat

Hỏi đáp, lịch cá nhân, đăng ký lớp và soạn đơn đều nhờ bằng lời trong khung chat. Chạy từ repo bằng
`.\.venv\Scripts\python.exe -X utf8 bk_agent.py` ([CLAUDE.md](../CLAUDE.md)).

## Cách dùng

Mọi tin nhắn của một cuộc trò chuyện vào vòng agent: model chọn tool theo ý của câu ([agent_runtime.md](agent_runtime.md)).
Route từ khóa của skill chỉ là gợi ý cho model. Lời chào, «bạn là ai», cảm ơn, tạm biệt do model trả lời theo persona
(`config/persona.yaml`), không qua vòng agent. Thiếu thông tin thì agent hỏi lại bằng thẻ ([ask_user.md](ask_user.md)).

Lệnh cố định duy nhất là `/hoi <câu hỏi>`: tra quy chế và văn bản của Trường, có trích nguồn, chạy bằng code, cả trong chat
dự án. Các lệnh `/` khác đã bỏ ngày 11/12/2026; tin bắt đầu bằng chúng chỉ là chữ thường.

| Việc | Cách nhờ |
|---|---|
| Lịch/lời nhắc | «14h30 ngày mai họp nhóm, nhắc trước 15 phút»: chat hiện bản nháp chờ xác nhận. |
| Đăng ký, hủy lớp hoặc học phần | «Đăng ký lớp 123456 kỳ 20261», «Đăng ký học phần IT1110 kỳ 20261»: bản nháp chờ xác nhận. |
| Tra lớp trong thời khóa biểu của kỳ | «IT1110 kỳ 20261 có lớp nào buổi chiều?», «Hôm nay học gì?». Chỉ đọc. |
| Tiến độ học tập | «CPA của mình bao nhiêu?». Quy tắc quy đổi đọc từ quy chế trong kho; kho không có bảng thì từ chối. |
| Chỉ đường | «Chỉ đường từ thư viện tới D9». |
| Soạn đơn/email | «Soạn đơn xin bảo lưu»: mở thẻ soạn đơn. |
| Tệp trên máy | Hỏi tìm tài liệu; cần bật công tắc ([computer_files.md](computer_files.md)). |
| Kết nối Google Calendar, hộp thư | Trang **Kết nối** (`/connections`). |
| Đổi model | Ô chọn model cạnh ô nhập, hoặc **Cài đặt model** (`/settings/models`). |
| Skill mở rộng | Nhờ bằng lời; xem, bật, tắt ở trang **Skills** (`/skills`). |

Trong lúc bản nháp đang chờ có thể bấm nút trên thẻ hoặc gõ «chốt» / «hủy». «Tiếp tục» chạy lại việc đang giữ. Hỏi câu khác
ở giữa thì bản nháp vẫn còn.

## Tệp đính kèm

Kéo thả, dán (Ctrl+V) hoặc nút **+** → «Thêm ảnh & tệp»: ảnh PNG/JPG, PDF, Word (DOCX, DOC), PowerPoint (PPTX, PPT), Excel
(XLSX, XLS) và TXT/CSV/MD. PDF, Word, PowerPoint tối đa 20 MB; ảnh, Excel và tệp chữ tối đa 8 MB (trong dự án, Excel và
tệp chữ cũng 20 MB). Phần chữ đọc được bị cắt ở 30.000 ký tự. Tệp hết hạn sau một giờ. Gửi tệp không kèm lời thì app hỏi
muốn làm gì. Menu **+** còn có soạn đơn, tạo lịch, đăng ký học phần, đăng ký lớp và «Tìm tài liệu trên máy».

Ảnh đọc bằng Tesseract `vie+eng` trên máy. Đọc kém (độ tin cậy trung bình dưới 85, hoặc từ 10% số từ dưới 70) mà có model
đọc ảnh thì app hỏi trước khi gửi ảnh cho model đó. Ảnh thô không lưu. Chữ mờ không được suy đoán; xem bảng trước khi chốt.

## Lịch cá nhân

Lịch luôn **lưu trên máy** và **chỉ nhắc qua Google Calendar**. Đã nối Google thì lịch mới được gửi lên đó; chưa nối thì bảng
xem trước báo rõ sẽ không có thông báo nhắc, nối sau thì nhắn «đưa lịch lên Google».

- Mọi lần thêm, sửa, xóa đều xem trước rồi mới ghi; trước khi ghi có kiểm tra trùng lịch.
- Cần ngày (hoặc thứ lặp), giờ bắt đầu và nội dung. Thiếu giờ kết thúc hay thời lượng thì dùng 30 phút. Giờ theo UTC+7.
- Sửa lịch vừa tạo thì giữ nguyên ID, không thêm bản sao.
- Xóa một mục trong lịch lặp chỉ xóa lần đó; có nhiều lịch khớp thì app hỏi chọn.
- Thông báo trên điện thoại phụ thuộc ứng dụng Google Calendar và thiết lập thiết bị.

Thiết lập Google: [google_calendar.md](google_calendar.md). Chưa nối mà việc cần Google thì chat giữ việc và hiện bước đăng
nhập; consent là thao tác của chủ tài khoản.

## HUST: app chọn lớp và đăng ký, sinh viên chỉ đăng nhập và tích reCAPTCHA

**Thời khóa biểu:** gửi tệp thời khóa biểu của kỳ (.xlsx hoặc .csv) vào chat. App giữ ở `data/tkb/`, đọc theo tên cột
(Mã_lớp, Mã_HP, Thứ, Thời_gian, Kíp, Tuần, SLĐK, SL_Max, Loại_lớp…); các dòng cùng Mã_lớp gộp thành một lớp. Có thể dán
dòng copy từ Excel kèm dòng tiêu đề, hoặc bảng lớp ở Bước 1 trên QLĐT.

**Chọn lớp:** «đăng ký lớp cho AC2010, AC2020» (thêm khóa nếu muốn). App chọn lớp chính (LT+BT, hoặc BT kèm LT) và lớp TN
nếu cần, bỏ lớp đã đủ chỗ, ưu tiên lớp ghi đúng khóa, tìm tổ hợp không trùng lịch. Cũng có thể nhắn thẳng mã lớp. Mã phải
có trong lời bạn hoặc trong tệp; mã do model tự sinh bị loại.

**Đăng ký lớp (QLĐT):** app hiện bảng, chờ duyệt, rồi mở cửa sổ Chrome riêng (không có Chrome thì Edge) và làm theo hướng
dẫn của Trường: Bước 1 tích lớp, Bước 2 «Xác nhận đăng ký», rồi đọc cột «KQ đăng ký». Hủy lớp làm tương tự. Sinh viên đăng
nhập Office 365 và tích reCAPTCHA, mỗi lần nhắn «tiếp tục»; app không giữ mật khẩu và không giải reCAPTCHA.

**Đăng ký học phần (ctt-sis):** sau khi duyệt, app mở trang «Đăng ký học phần» của ctt-sis, thêm hoặc xóa mã rồi bấm «Gửi
đăng ký». Nút này gửi cả bảng: bảng có môn ngoài bản nháp thì app không đụng gì và cho xem bảng để duyệt lại. Sinh viên chỉ
đăng nhập ctt-sis.

Phần tử trên trang được tìm theo chữ hiển thị; không thấy đúng một lần thì app dừng, không bấm đoán. Đăng ký lớp trên
trang thật sau đăng nhập chưa được thử (test chạy trên `tests/fixtures/qldt_mock.html`), lần chạy thật đầu tiên cần theo dõi.

## Đồ thị riêng và kiểm tra trùng lịch

`data/private_graph.sqlite3` giữ môn học, lớp, tín chỉ, tiên quyết, lịch hẹn, deadline của sinh viên
([private_graph.md](private_graph.md)). Nhắn «ghi nhận…» kèm bảng điểm hay TKB để xem trước rồi lưu; trường chưa biết giữ
trống. Dữ kiện sinh viên khai không có nghĩa đã được Trường xác nhận.

Giờ tiết theo bảng khung giờ của CTT (`timeutil.PERIOD_TIMES`): tiết 1–3 = 06:45–09:10; 4–6 = 09:20–11:45; 7–9 =
12:30–14:55; 10–12 = 15:05–17:30; 13–14 = 17:45–19:15. Tuần học là tuần năm học (`config/school_calendar.yaml`): lớp đưa
vào lịch bắt đầu ở buổi sắp tới, dừng ở buổi cuối, bỏ tuần không học và ngày lễ. Giờ kết thúc bằng giờ bắt đầu lịch khác
không tính trùng; lịch lặp không hạn được kiểm tối đa một năm.

## Lưu trữ và giới hạn

Hội thoại, bản nháp và biên nhận lưu ở `data/chat.sqlite3` (hoặc PostgreSQL). Cùng `request_id` chỉ thực hiện một lần; tắt
app giữa thao tác thì không tự chạy lại. Chưa có tự đăng ký đúng giờ mở cổng, chưa tự tìm lớp thay thế. App chỉ cho một
người dùng trên máy của họ.

Test: `tests/chat/`, `tests/agent/`, `tests/registration/`, `tests/personal_calendar/`.

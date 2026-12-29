# Gửi email sinh viên qua Gmail

Chỉ còn Gmail: chủ dự án bỏ gửi qua Outlook ngày 2026-12-07 (`/mail/outlook/…` trả 404; tệp
`data/student-mail-outlook-*` cũ không còn được đọc và có thể xóa tay).

Skill "Soạn đơn và email" luôn có nút "Mở ứng dụng email" (mailto) và "Tải bản nháp". Người vận hành có thể bật
thêm việc gửi thư **từ tài khoản của chính sinh viên**. Thư chỉ được gửi sau khi sinh viên bấm «Xác nhận gửi»
trên thẻ. Không lệnh chat, tool của agent hay model nào gửi được thư.

## Bật tính năng

Cần đủ cả ba điều kiện. Thiếu điều kiện nào thì thẻ chỉ có mailto như cũ.

1. Trong `.env`, đặt `STUDENT_MAIL_SEND_ENABLED=true`. Mặc định là `false`.
2. Có file cấu hình OAuth của Gmail:
   - **Gmail**: `data/student-mail-gmail-client.json`. Đây là file "OAuth client ID" tải từ Google Cloud Console, cùng định
     dạng với `data/google-calendar-client.json`.
     - Loại *Desktop app* (nên dùng): không phải khai báo địa chỉ quay về.
     - Loại *Web application*: khai báo `http://127.0.0.1:8000/v1/student-requests/mail/gmail/callback`, và app phải nghe ở
       cổng 8000.
     - Bật Gmail API. Scope chỉ gồm `gmail.send`, `openid`, `email`.
   - File nằm trong `data/` và không được commit.
   - Không cần chép tay: trong Trình kết nối, bấm «Kết nối» ở Gmail chưa thiết lập sẽ mở khung thiết lập, rồi chọn tệp JSON tải từ Google (`POST …/mail/gmail/client`). App kiểm tra rồi lưu mã hóa DPAPI ở `data/student-mail-<provider>-client.bin`; tệp `.bin` được ưu tiên hơn tệp `.json` chép tay (`app/core/oauth/clients.py`).
3. Sinh viên bấm «Kết nối Gmail» trên thẻ, rồi đồng ý trên trang của Google.
   - Token được mã hoá bằng Windows DPAPI theo người dùng Windows hiện tại, lưu ở `data/student-mail-<provider>-token.bin`.
   - «Ngắt kết nối» xoá file token, kể cả khi tính năng đang tắt.
   - Muốn thu hồi hẳn quyền thì vào trang tài khoản Google.

Người nhận chỉ là các địa chỉ có trong bảng thủ tục đã đối chiếu. Biến cũ `STUDENT_MAIL_ALLOWED_DOMAINS` không còn
tác dụng: người nhận luôn lấy từ dòng của bảng, nên thêm tên miền không thêm được người nhận nào mà chỉ nới phép kiểm.

**Gmail và quy định của Ban Đào tạo:** bài hướng dẫn của Ban Đào tạo bắt buộc dùng email trường. Thư gửi từ
Gmail cá nhân có thể không được xử lý, nên thẻ hiện cảnh báo khi tài khoản đã kết nối không thuộc `hust.edu.vn`.
Email trường (`@sis.hust.edu.vn`) chạy trên Microsoft 365, nên từ khi bỏ Outlook, thư theo mẫu gửi từ app thường
mang cảnh báo này; sinh viên vẫn có nút «Mở ứng dụng email» để tự gửi từ hộp thư trường.

## Luồng

1. Sinh viên điền mẫu, rồi bấm «Xem trước email» (`POST /v1/student-requests/draft`, như cũ).
2. «Chuẩn bị gửi» gọi `POST …/mail/prepare` với mẫu, các trường đã điền, nhà cung cấp và tệp đính kèm.
   - Server dựng lại người nhận, tiêu đề và nội dung giống hệt bản xem trước. Client không gửi được `to`, `subject` hay `body`.
   - Server kiểm tra người nhận theo allowlist, rồi lưu một kế hoạch bất biến trong RAM.
   - Kế hoạch hết hạn sau 10 phút. Server trả `plan_id` và `nonce`.
3. Thẻ hiện đủ: từ ai, tới ai, tiêu đề, nội dung, tệp đính kèm, và tóm tắt "Gửi 1 thư tới 1 người nhận (nội bộ HUST)".
4. «Xác nhận gửi tới …» gọi `POST …/mail/confirm` với `plan_id` và `nonce`.
   - Kế hoạch bị xoá ngay khi dùng, nên chỉ gửi được một lần.
   - Trước khi gửi, server kiểm tra lại allowlist, tài khoản đang kết nối, giới hạn tần suất và thư trùng.
5. Thẻ hiện biên nhận (giờ gửi, từ, tới). Server không lưu nội dung thư (chỉ mã chống trùng, xem Giới hạn);
   bản lưu nằm trong mục Thư đã gửi của sinh viên.

## Email soạn tự do (khi bật `AGENT_MAIN_PATH`)

Ngoài mẫu đơn, sinh viên có thể nhờ agent viết một email bất kỳ gửi bất kỳ ai, từ Gmail
(`docs/agent_main_path_plan.md` 5h; chủ dự án mở người nhận ra mọi địa chỉ ngày 2026-12-04).

1. Agent gọi tool `compose_message` (`app/skill_runtime/student_requests/agent_tools.py`). Tool chỉ mở thẻ
   `student_message_draft` (`web/src/cards/MessageDraftCard.tsx`) với tiêu đề và nội dung soạn sẵn. Tool không gửi,
   không prepare, không import module mail.
2. Người nhận chỉ được điền sẵn khi sinh viên tự viết địa chỉ đó trong lời nhắn của lượt này, hoặc nó có trong bảng
   thủ tục. Địa chỉ lấy từ tệp đính kèm, kết quả tool hay do model đoán
   thì bị bỏ, ô để trống cho sinh viên gõ.
3. Sinh viên sửa rồi bấm «Xem trước email». Thẻ có «Mở ứng dụng email», «Sao chép», và khi đủ ba điều kiện ở trên thì
   có hộp gửi. Sửa sau khi xem trước thì phải xem trước lại.
4. «Chuẩn bị gửi» gọi `POST /v1/student-requests/mail/prepare-message` (`to`, `subject`, `body`, `provider`; cấm khóa
   lạ, không có tệp đính kèm). `message_rules.py` kiểm: đúng một địa chỉ (không tên hiển thị, không danh sách, không
   xuống dòng), tiêu đề một dòng (≤ 200 ký tự), nội dung ≤ 8.000 ký tự. Người nhận ngoài `hust.edu.vn` thì kế hoạch ghi
   «ngoài HUST» và có cảnh báo; cảnh báo «Ban Đào tạo yêu cầu email trường» không áp cho thư tự do. Kế hoạch được
   khóa như thư theo mẫu, `confirm` kiểm lại địa chỉ thay cho bảng thủ tục.
   Giới hạn tần suất và chặn gửi trùng dùng chung với thư theo mẫu.

Ngoài phạm vi: nhiều người nhận, CC/BCC, tệp đính kèm, đọc hay trả lời thư đến.

## Giới hạn

- Mỗi thư một người nhận, không có CC/BCC.
- Đính kèm: tối đa 3 tệp JPG, PNG hoặc PDF, tổng 2,5 MB (cả thư gửi base64 trong một request).
  - Trình duyệt thu nhỏ ảnh lớn hơn 600 kB về JPEG cạnh dài 1600 px trước khi tải lên.
  - Server kiểm tra phần đầu file có khớp kiểu đã khai báo không, và chỉ giữ tệp trong RAM.
- Tối đa 3 thư mỗi 10 phút và 10 thư mỗi ngày.
- Thư giống hệt (cùng tài khoản gửi, người nhận, tiêu đề, nội dung, tệp) bị chặn trong 24 giờ.
- Lỗi chắc chắn chưa gửi (lỗi trước khi gọi mạng, mất mạng hoặc DNS lỗi, mã 4xx) không giữ khóa chống trùng.
  Mã 5xx, mã 2xx/3xx lạ hay mất kết nối giữa chừng thì báo "có thể đã gửi" và giữ khóa.
- Chỉ khi máy chủ đăng nhập báo `invalid_grant` thì phiên mới bị xóa, kèm tệp đánh dấu `student-mail-<provider>-token.expired` (rỗng) để trang Trình kết nối giữ dòng đó với «Kết nối lại» / «Gỡ» (`status` trả `expired`; `?check=true` làm mới phiên ngay, không gửi thư); lỗi tạm thời (5xx, 429) giữ phiên và báo thử lại sau.
- Khóa chống trùng được giữ qua lần khởi động lại app (review F096):
  - File `data/student-mail-sent.json` (không commit) chỉ chứa `{"version": 1, "sent": {mã sha256: giờ UTC}}`.
    Không lưu người nhận, tiêu đề, nội dung hay tệp; mã sha256 tính từ tài khoản gửi, người nhận, tiêu đề, nội dung và tệp.
  - Mã được ghi ngay khi giữ chỗ, trước khi gọi mạng, nên app tắt giữa lúc gửi vẫn tính là "có thể đã gửi".
    Lỗi chắc chắn chưa gửi thì xóa mã khỏi file.
  - Mỗi mục giữ 24 giờ theo giờ thật (UTC), mục cũ hơn bị bỏ khi đọc và khi ghi lại.
  - File được đọc ở lần xác nhận gửi đầu tiên và ghi nguyên tử (file tạm `….json.tmp` rồi `os.replace`) dưới khóa.
  - File hỏng hoặc không đọc được: ghi cảnh báo vào log và bắt đầu với khóa rỗng, để việc gửi không bị chặn mãi;
    lần gửi kế tiếp ghi đè bằng file hợp lệ. Mục sai dạng bị bỏ qua. Ghi file lỗi chỉ ghi cảnh báo: khóa trong RAM
    vẫn chặn trùng cho tới khi app khởi động lại.
- Bộ đếm tần suất (3 thư / 10 phút, 10 thư / ngày) và kế hoạch vẫn chỉ nằm trong RAM, nên mất khi khởi động lại app.

## Rủi ro và cách giảm

| Rủi ro | Cách giảm |
|---|---|
| Quyền `gmail.send` cho phép gửi tới bất kỳ ai | Người nhận chỉ lấy từ bảng thủ tục. Allowlist được kiểm ở server lúc prepare và lúc confirm. Không xin quyền đọc hộp thư. Có nút ngắt kết nối. |
| Prompt injection: tài liệu hoặc tin nhắn chứa "gửi email tới X" | Model không có tool gửi. Chỉ hai module `student_requests.py` và `mail_send.py` import phần gửi (có test kiểm tra). Thân thư dựng từ các trường sinh viên điền, không lấy từ model hay corpus. |
| Gửi nhầm (sai người, sai nội dung, bấm đúp) | Kế hoạch bất biến, dùng một lần, hết hạn sau 10 phút. Nút ghi rõ địa chỉ nhận. Nút bị khoá sau lần bấm đầu. Thư trùng bị chặn. |
| Mất kết nối giữa chừng, không rõ thư đã đi chưa | Server báo "có thể đã gửi, kiểm tra Thư đã gửi" và chặn gửi lại cùng nội dung trong 24 giờ, kể cả sau khi khởi động lại app. |
| Trang web khác gọi API (CSRF) | Server kiểm tra `Origin` và `Sec-Fetch-Site`, chỉ nhận `Content-Type: application/json`, app không bật CORS, và bước confirm cần `nonce`. |
| Lộ token | Token mã hoá DPAPI. Token không xuất hiện trong response, URL chuyển hướng, log hay prompt. Endpoint của Google cố định trong code. |

## Thiết kế học từ OpenClaw (MIT)

- Gating theo `requires` của skill: tính năng chỉ có khi đủ cờ, đủ file cấu hình và đã kết nối tài khoản.
- `exec-approvals`: kế hoạch đã duyệt được ràng buộc, mọi sửa đổi sau đó bị bỏ qua, mỗi lần duyệt chỉ gửi một lần, mặc định là từ chối.
- `matchesImapSender` (`extensions/imap/src/sender-gate.ts`): mục `@domain` khớp đúng tên miền.
  - Hàm này được viết lại trong `mail_send.matches_recipient`, có ghi nguồn trong comment, và áp cho người nhận.
- `gmail.md`: nội dung bên ngoài là dữ liệu không tin cậy, và quyền được tách riêng.
- Khác OpenClaw: bản nháp giữ ở server thay vì trong hộp thư.
  - Tạo nháp trong hộp thư cần quyền `gmail.compose`, rộng hơn quyền chỉ gửi.

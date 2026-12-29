# Google Calendar và lịch công việc

Mở trang Trình kết nối → Google Calendar (`/connections/google`) để xem hướng dẫn ngay trong app.

## OAuth client: dùng chung hoặc tự tạo

- **Bản đóng gói** đi kèm một client loại Desktop dùng chung của chủ dự án (`config/google-client.json` trong thư mục cài,
  không nằm trong git). Sinh viên chỉ bấm «Kết nối» rồi đăng nhập. Client loại này không giữ được bí mật; phần bảo vệ là
  PKCE, `state` dùng một lần và địa chỉ quay về chỉ nằm trên máy.
- **Client tự tạo** được ưu tiên hơn client đi kèm (`google_calendar.client_file()`). Bản chạy từ repo cần cách này. Nên tạo
  loại **Desktop app**: Google nhận địa chỉ `http://127.0.0.1` ở mọi cổng nên không phải khai báo gì. Loại Web application vẫn
  dùng được, nhưng phải khai báo đúng `http://127.0.0.1:8000/v1/google/callback`, và chỉ chạy khi app nghe ở cổng đó.

Tự tạo client, làm một lần:

1. Trong [Google Cloud Console](https://console.cloud.google.com/), bật Google Calendar API.
2. Cấu hình consent screen trong Google Auth Platform (Gmail cá nhân: loại **External**). Vào **Audience → Test users → Add users** và thêm email sẽ kết nối, **kể cả email chủ project**: app ở chế độ Testing chặn mọi tài khoản ngoài danh sách với lỗi `403 access_denied` (“chưa hoàn tất quy trình xác minh của Google”). Ở chế độ Testing refresh token hết hạn sau 7 ngày; muốn tránh thì **Publish app** (dùng cá nhân không cần Google xác minh, chỉ hiện cảnh báo “chưa xác minh”, bấm Tiếp tục).
3. Tạo OAuth client loại **Desktop app**.
4. Bấm **Download JSON** trên trang client, rồi trong app mở Trình kết nối → Google Calendar (trang `/connections/google`) và bấm **Chọn tệp JSON…**. App kiểm tra tệp (client ID, client secret; với loại Web application thì cả redirect URI) và chỉ giữ `client_id`, `client_secret`, lưu mã hóa DPAPI ở `data/google-calendar-client.bin` (`app/core/oauth/clients.py`). Cách cũ vẫn dùng được: chép tay JSON vào `data/google-calendar-client.json` (khóa gốc `installed` hoặc `web`); khi đã có tệp `.bin` thì tệp `.bin` được ưu tiên, và lần tải lên sau đổi tên tệp chép tay thành `.json.old`. Endpoint OAuth luôn cố định tới Google; app không sử dụng endpoint tùy ý từ file.
5. Trong app, nhắn “kết nối Google Calendar” rồi bấm đăng nhập và cấp quyền trong chat.

OAuth dùng thư viện `google-auth-oauthlib`, PKCE, state dùng một lần có TTL 10 phút và cookie HttpOnly SameSite=Lax để gắn với trình duyệt khởi tạo. Google trả về `http://127.0.0.1:<cổng của app>/v1/google/callback` (`google_calendar.redirect_uri()`, cổng lấy từ `app/core/address.py`); không dùng `localhost` thay cho `127.0.0.1` trong luồng này. App dành cho một người dùng trên máy local.

Scope: `https://www.googleapis.com/auth/calendar.events.owned`. Chỉ gửi tới lịch chính (`primary`) của người cấp quyền. Không đọc hoặc thu thập mật khẩu Google/HUST. Token lưu ở `data/google-calendar-token.bin`: Windows dùng DPAPI gắn với tài khoản hệ điều hành, POSIX dùng file quyền 0600. Thông tin OAuth không đưa vào API trạng thái. Trạng thái “đã kết nối” cần token đọc được và có `refresh_token`; khi Google trả `invalid_grant` (quyền đã bị thu hồi hoặc hết hạn hẳn) app xóa token local, để lại tệp đánh dấu `data/google-calendar-token.expired` (rỗng, không chứa bí mật) và yêu cầu kết nối lại. `GET /v1/google/status` trả thêm `expired`; với `?check=true` (trang Trình kết nối) app thử làm mới phiên ngay, mất mạng thì không tính là hết phiên. Dịch vụ hết phiên vẫn nằm ở tab «Của bạn», nhãn «Hết phiên đăng nhập», có «Kết nối lại» và «Gỡ»; kết nối lại hoặc ngắt kết nối thì xóa tệp đánh dấu. App không xin `include_granted_scopes`: Gmail có thể dùng chung OAuth client, và khi đó Google trả thêm quyền Gmail khiến oauthlib từ chối token (“Scope has changed”), nên mọi lần kết nối đều thất bại. Ngắt kết nối xóa token local; muốn thu hồi quyền ở Google, dùng [trang kết nối tài khoản](https://myaccount.google.com/connections).

## Lịch chung và công việc dự kiến

Sự kiện có nhóm `study`, `work`, `personal`, `registration` và trạng thái `tentative` (dự kiến) hoặc `confirmed` (đã xác nhận). Kiểm tra trùng giờ áp dụng cả với lịch dự kiến.

## Gửi lịch và nhắc giờ

Lịch Google được thêm, đọc và xóa qua chat (“thêm lịch … vào Google Calendar”). Mỗi sự kiện được tạo hoặc cập nhật riêng, và trả kết quả từng mục nếu chỉ thành công một phần. ID Google được tạo từ UUID local nên gửi lại không tạo bản sao. App chỉ cập nhật sự kiện thuộc về nó, nhận biết qua private extended property. PATCH kèm ETag nếu có để tránh ghi đè thay đổi đang diễn ra. Xóa cũng kèm ETag: nếu lịch đã bị sửa trên Google sau khi đọc (412), app báo chưa xóa và cần đọc lại, không thử lại mãi. Mất mạng hoặc Google lỗi 5xx khi đọc lịch trước bước ghi thì bản nháp được giữ để nhắn “tiếp tục”; khi gửi/xóa nhiều mục, lỗi kết nối đầu tiên (hoặc quá 60 giây cho cả lượt) dừng phần còn lại để thử lại sau. Lịch đã hủy trên Google không tự khôi phục. API `POST /v1/google/sync` (gửi từ planner SQLite cũ) đã được gỡ ngày 2026-11-16.

Đây là **gửi một chiều khi chốt trong chat**, chưa phải đồng bộ nền hay hai chiều. Sửa trên Google không đưa ngược vào dữ liệu local. Các sự kiện đã nhập bằng `.ics` trước đó không được tự nhận diện nên có thể trùng nếu tiếp tục gửi cùng nội dung qua OAuth. Thông báo đã gửi lên Google do Google Calendar xử lý, phụ thuộc cài đặt thiết bị/quyền thông báo; không cần giữ app local mở để Google thực hiện nhắc. Nhắc trình duyệt local vẫn cần tab/server mở.

**Google là nơi nhắc duy nhất.** Lịch mới luôn lưu trên máy; khi Google đã kết nối thì được gửi thêm lên Google để nhắc, chưa kết nối thì bảng xem trước báo rõ là sẽ không có nhắc; lịch đó mang cờ `google_copy`. Sửa lịch có cờ thì bản Google được cập nhật theo; xóa cả lịch hoặc cả chuỗi thì xóa bản Google; xóa một buổi của lịch lặp thì thêm `EXDATE` vào chuỗi trên Google. Mỗi lần ghi lưu etag Google trả về (`google_etag`); lần sau etag trên Google khác thì lịch đã được sửa trên Google: app không ghi đè, không xóa, hiện bản đang có trên Google và hỏi — nhắn “ghi đè lên Google” để ghi bản trong ứng dụng. (Trước đây etag được đọc ngay trước khi ghi nên một lần sửa trên Google từ trước bị ghi đè.) Lịch bị xóa trên Google thì báo chưa cập nhật. Google lỗi hay mất phiên không làm hỏng thay đổi local: câu trả lời báo phần Google chưa xong và nhắn “tiếp tục” gửi lại theo bản trên máy lúc đó. Lịch không có cờ (chỉ lưu trên máy, hoặc tạo trước thay đổi này) không động tới Google; “đưa lịch số N lên Google” hoặc “đưa tất cả lịch cũ lên Google” lập bản nháp `calendar_mirror` (xem trước, card «Cho phép một lần» như mọi lần ghi lên Google; trước 2026-12-08 chỉ cần gõ “ok” trong 15 phút) rồi mới gắn cờ và gửi lên. Luồng tìm giờ trống rồi xếp lịch (`agent_run`) theo cùng quy tắc chọn kênh. Code: `before_intent` trong `app/skill_runtime/personal_calendar/calendar_turns.py`; `copy_to_google`, `mirror_delete`, `retry_google`, `overwrite_google`, `mirror_request` trong `app/skill_runtime/personal_calendar/google_mirror.py`.

Mỗi sự kiện có popup reminder theo `reminder_minutes` (0–1440); trong chat có thể yêu cầu email reminder. Không tạo người tham dự hoặc gửi lời mời. Không tự sửa lịch khác trong tài khoản. Chat BK-Copilot đã bổ sung thêm/đọc/xóa lịch Google, kiểm tra trùng và chốt bảng trước khi thêm; chat BK-Copilot là giao diện thao tác. Xem [hướng dẫn chat](chat_agent.md).

## Model nào được nhận lịch Google

Google cấm đưa dữ liệu lịch cho nơi dùng nó để huấn luyện AI. Gói miễn phí của Gemini và một số model của OpenRouter có dùng. Chính sách của DeepSeek nêu
việc huấn luyện và không nói rõ có trừ API hay không. App không nhìn được key thuộc gói nào, nên không đưa lịch Google cho ba nơi này (chủ dự án chốt 2026-12-30; `app/core/models/google_rule.py`).

- **Nhận biết** theo địa chỉ API (`google_rule.HOSTS`), nên model tự thêm cũng tính. Model của agent hoặc model trả lời là một trong ba nơi đó thì cả
  lượt bị chặn. Chạy với `MODEL_SOURCE=env` thì không chặn: người phát triển tự chọn nơi gửi.
- **Mở chặn**: sinh viên tích «Cho model này đọc lịch Google của tôi» ở Cài đặt model → Nâng cao, tức là xác nhận gói của họ không dùng nội dung để
  huấn luyện AI (tùy chọn `google_calendar`). Đổi key hoặc địa chỉ thì phải tích lại.
- **Khi bị chặn**: `read_schedule` và `find_free_slots` chỉ đọc lịch trên máy và nói lý do trong `coverage`, để model không bảo lịch Google đang trống.
  Lệnh đọc, xóa và đưa lịch lên Google do app tự chạy, không qua model, nên vẫn như cũ.
- **Đổi model giữa cuộc trò chuyện**: câu trả lời có thể chứa lịch Google được đánh dấu khi lưu (`app/core/google_data.py`, khóa `google_calendar_data` trong
  payload). `read` là lượt đó có đọc Google; `earlier` là model của lượt đó đã thấy một câu có dấu. Model bị chặn chỉ nhận một dòng thay chỗ; bản tóm
  tắt gộp câu đó, lượt chạy dở, kết quả đọc cũ và kết quả tìm hội thoại cũ cũng được lọc.
- **Ghi nhớ**: bộ nhớ đi theo mọi model về sau, nên các lượt xem lại chạy nền bỏ qua câu trả lời `read`, và ghi nhớ của agent trong lượt có đọc Google
  phải chờ sinh viên duyệt ([memory.md](memory.md)).

Giới hạn: câu trả lời lưu trước 2026-12-30 không có dấu, và lịch sử trò chuyện trên PostgreSQL cũng không có. Điều sinh viên tự gõ về lịch của mình
không phải dữ liệu lấy từ Google nên không bị chặn. App không kiểm được nơi khác ngoài ba địa chỉ trên có huấn luyện hay không.

## Hai luồng HUST

- Đăng ký học phần: https://ctt-sis.hust.edu.vn/Students/CoursesRegister.aspx
- Đăng ký lớp/lịch học: https://qldt.hust.edu.vn/students/learn/class-registration

Theo thông tin người dùng cung cấp, mỗi cổng có luồng đăng nhập riêng:

- **Đăng ký học phần (SIS):** đăng nhập bằng tài khoản trường, sau đó hệ thống thường yêu cầu nhập thêm một tài khoản khác do trường cấp. Khi xây adapter cần giữ riêng hai bước và hai tài khoản; chưa có thông tin về biểu mẫu hoặc cơ chế xác thực của tài khoản thứ hai.
- **Đăng ký lớp/lịch học (QLĐT):** đăng nhập bằng tài khoản theo email Office của trường. Chưa khảo sát chuyển hướng đăng nhập hoặc yêu cầu MFA thực tế.

Theo mô tả người dùng, đăng ký học phần giúp được ưu tiên đăng ký lớp cho môn đó; quy tắc này chưa được xác minh từ tài liệu chính thức.

BK-Copilot đã có adapter Playwright để mở cổng, quét lớp, đăng ký/hủy theo selector đã kiểm chứng và chụp kết quả. Cấu hình selector sau đăng nhập vẫn chưa được khảo sát bằng tài khoản thật, nên `audited` đang false và chưa gửi đăng ký thực tế. Khảo sát Chrome đã thấy SIS có CAPTCHA. Mọi đăng nhập diễn ra trực tiếp trong cửa sổ trình duyệt do người dùng kiểm soát; không nhận mật khẩu qua chat và không gọi API tập trung của trường. Xem [luồng chat và phần còn thiếu](chat_agent.md).

Tài liệu tham khảo: [Google OAuth web-server](https://developers.google.com/identity/protocols/oauth2/web-server), [Events insert](https://developers.google.com/workspace/calendar/api/v3/reference/events/insert), [Events resource](https://developers.google.com/workspace/calendar/api/v3/reference/events).

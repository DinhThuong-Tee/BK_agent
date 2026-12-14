# Ra lệnh ngay trong cuộc chat

BK-Copilot chạy bằng `.\.venv\Scripts\python.exe run_local.py`, dùng `http://127.0.0.1:8000/`.
Hỏi đáp, lịch cá nhân và biểu mẫu đơn/email đều thao tác trong chat. Các đường dẫn `/planner` và `/requests` cũ chuyển về chat.

## Cách dùng

Một tin nhắn đi qua ba lớp, theo thứ tự:

1. **Lệnh cố định** (mục bên dưới, `app/core/chat/commands.py`): chạy bằng code, không gọi AI. Ngay sau đó (ngoài chat dự án), tin nhắn chỉ là lời chào, "bạn là ai", "bạn làm được gì", cảm ơn hay tạm biệt được trả lời ngay từ mẫu trong `config/persona.yaml`, không gọi AI, không tra quy chế ([system_prompt.md](system_prompt.md)).
2. **Route từ khóa** của từng skill (thẻ soạn đơn, quản lý kết nối/dự án/skill) và cổng `app/core/tasks/gate.py`: câu hỏi thuần trong cuộc chat không có việc đang chờ đi thẳng tới tra cứu quy chế, không gọi AI hiểu yêu cầu.
3. **AI hiểu yêu cầu** cho các tin nhắn còn lại, kể cả khi không có từ “lịch”, “tạo”, “đăng ký”; mô hình đọc danh sách skill dựng từ `SKILL.md` của từng skill (mỗi skill có “dùng khi / không dùng khi” và các action), chọn skill khớp; tin nhắn không thuộc skill nào được coi là câu hỏi và đi tới tra cứu quy chế. Các câu như “Tối mai bảy rưỡi có trận bóng, đừng để mình quên nhé”, “Buổi đó muộn hơn nửa tiếng” được hiểu cùng ngữ cảnh đang chờ, lịch vừa tạo và danh sách vừa đọc. Nếu thiếu thông tin hoặc chưa rõ đối tượng, chatbot hỏi lại trước khi thao tác. Câu hỏi kiến thức đi vào RAG; phần trao đổi này được giữ để hiểu câu hỏi tiếp theo và làm rõ chủ đề trước khi tra cứu.

Bộ đọc cục bộ cho giờ/ngày rõ ràng và câu sửa ngắn được giữ làm phương án dự phòng khi AI không phản hồi. Không tự bỏ dữ kiện chưa hỗ trợ để ép thành một lịch khác. Một số điều khiển rõ ràng như “chốt lịch”, “tiếp tục”, gửi Telegram User ID vẫn xử lý trực tiếp. `INTENT_LOCAL_FAST_PATH=true` cho phép ưu tiên bộ đọc cũ khi cần kiểm thử/chạy tối giản; mặc định **false** để ưu tiên hiểu ngữ nghĩa.

Cấu hình bộ hiểu yêu cầu riêng: `INTENT_BASE_URL`, `INTENT_API_KEY`, `INTENT_MODEL`, `INTENT_FALLBACK_MODELS` (phân cách bằng dấu phẩy), `INTENT_TIMEOUT_SECONDS`, `INTENT_DISABLE_THINKING`. Theo lựa chọn người dùng, bản cài hiện tại dùng `rouyea98/qwen3.8-max` qua XAH; key tham chiếu `XAH_API_KEY`. `ADVISORY_MODEL` và cấu hình DeepSeek cho trả lời RAG vẫn độc lập. API bên ngoài vẫn có thể timeout: khi đó chỉ dùng cách dự phòng đủ chắc chắn, còn lại báo chưa thực hiện và giữ tác vụ, không chuyển nhầm sang trả lời HUST.

Vòng lặp đọc lịch → tìm trống → lập bảng và bộ nhớ nhiều bản nháp được mô tả tại [agent_runtime.md](agent_runtime.md). Chốt bảng mới lưu lịch; chưa điều phối chuỗi thao tác HUST tùy ý.

Đánh giá trực tiếp bằng **dữ liệu giả lập**, không dùng lịch/hội thoại thật: `python scripts/evaluate_intent_quality.py`. Báo cáo `reports/intent_quality_2026-10-23.json` ghi kết quả DeepSeek ở giai đoạn trước, chưa phải đánh giá diện rộng cho Qwen hiện tại. Kiểm tra agent Qwen mới: `python scripts/probe_agent_workflow.py --live`; kết quả tổng hợp tại `reports/agent_phase1_validation.md`. Kiểm thử offline nằm ở `tests/routing/test_semantic_understanding.py` và `tests/agent/test_agent_runtime.py`.

Lịch cá nhân mặc định **lưu local và nhắc qua Telegram**; nếu câu nhắn không nêu kênh và Google Calendar đã kết nối, lịch mới được gửi thêm lên Google Calendar (nhắc ở cả hai bên). Nêu rõ “Telegram” hoặc “Google Calendar” thì chỉ dùng kênh đó; không tự chuyển các sự kiện Google cũ sang Telegram. Đăng ký HUST vẫn giữ luồng riêng.

Các cách viết `18h5p`, `18h30p`, `nhắc trước 5p`, `nhắc đúng giờ`, `không nhắc trước` cũng được bộ đọc dự phòng hỗ trợ; hai cách cuối đặt thời gian nhắc trước bằng 0. Nếu chỉ nêu giờ mà chưa có ngày, chatbot giữ bản nháp và hỏi ngày; có thể trả lời “hôm nay” hoặc “ngày mai”. Bộ đọc này giúp một số câu rõ nghĩa tiếp tục hoạt động khi dịch vụ AI lỗi, còn chế độ mặc định vẫn ưu tiên hiểu bằng AI.

Sau khi lưu một lịch Telegram trong phiên chat, app nhớ ID của lịch đó để các câu sửa ngắn cập nhật đúng lịch vừa tạo. Mỗi lần sửa hiện bảng và cần “chốt lịch”; giữ nguyên ID, không thêm bản sao và không tính trùng với chính sự kiện cũ. Nếu chưa có lịch đích rõ ràng hoặc đã bị xóa thì hỏi lại, không tự chọn lịch khác. Cơ chế này không tự khôi phục ngữ cảnh cho những lịch đã tạo trước bản cập nhật, không sửa Google và không thay đổi đăng ký lớp.

- “Thêm lịch làm báo cáo ngày mai từ 14h đến 16h, nhắc trước 20 phút.”
- “Nhắc tập thể dục thứ Hai và thứ Tư hàng tuần, 7h–7h30.”
- “Đọc lịch của tôi từ 25/10/2026 đến 31/10/2026.”
- “Xóa lịch báo cáo ngày 26/10/2026.” Nếu trùng nhiều lịch, chatbot hỏi chọn số; có thể trả lời “xóa số 2”.
- “Đăng ký học phần it1110, mi1110 học kỳ 20261.”
- “Đăng ký lớp 123456 và 654321 học kỳ 20261.” Các mã trong ví dụ chỉ minh họa.
- “Tiếp tục” sau khi đăng nhập/bổ sung dữ kiện hoặc khi kết nối bị gián đoạn.
- “Hủy tác vụ” bỏ phần đang chờ; không hoàn tác các thao tác đã thành công.

Nút **+** trong ô chat mở bốn mục: **Tạo lịch cá nhân**, **Đăng ký học phần**, **Đăng ký lịch học**, **Thêm ảnh & tệp**. Ba mục đầu điền lời nhắn gợi ý để bổ sung thông tin rồi gửi; có thể gõ yêu cầu trực tiếp mà không mở menu. Menu hỗ trợ phím mũi tên, Enter và Escape.

Có thể dán ảnh bằng **Ctrl+V**, kéo thả hoặc chọn ảnh PNG/JPEG và tệp TXT/CSV/MD từ máy, tối đa **8 MB mỗi tệp**. Mỗi tin nhắn đính kèm một tệp; chọn tệp mới thay tệp đang chọn. Ảnh có xem trước, tên/dung lượng và nút **×** để bỏ trước khi gửi. Văn bản dùng UTF-8, tối đa 30.000 ký tự; chưa hỗ trợ PDF. Viết yêu cầu đi kèm: thêm lịch, đăng ký học phần hoặc đăng ký lớp. Nếu chỉ gửi ảnh, chatbot hỏi bạn muốn thực hiện việc gì. Dữ kiện mờ/thiếu cần được bổ sung; không dùng tên môn thay thế mã bắt buộc. OCR tiếng Việt/Anh đã cài trong `.tools/Tesseract` trên máy phát triển; ảnh khó đọc vẫn có thể nhận sai chữ/số nên cần xem bảng trước khi chốt.

AI dùng cấu hình DeepSeek hiện có để trích xuất JSON có kiểu; chương trình thực hiện các thao tác được cho phép. Chỉ cần ngày hoặc thứ lặp, giờ bắt đầu và nội dung để thêm lịch. Giờ kết thúc/thời lượng là tùy chọn: khi thiếu, dùng mặc định 30 phút để lưu Google Calendar, hiển thị giờ bắt đầu và ghi chú mặc định trong bảng chờ chốt. Ví dụ: “10h30 ngày mai đi họp với thầy” không bị hỏi giờ kết thúc. Nếu cung cấp giờ kết thúc/thời lượng, giữ đúng dữ kiện đó. Thời lượng mặc định cũng áp dụng khi sự kiện sang ngày kế tiếp và khi lặp hàng tuần. Giờ theo UTC+7. Với lịch hàng tuần không nêu ngày bắt đầu, lấy lần đầu sắp tới; có thể lặp không hạn hoặc nêu ngày kết thúc. Mô hình có thể hiểu sai yêu cầu; đọc lại kết quả trong chat và yêu cầu sửa/xóa nếu cần. Hiện hỗ trợ thêm, đọc, xóa; chưa có công cụ chỉnh sửa sự kiện Google bằng chat.

## Lệnh cố định

Gõ lệnh ở đầu tin nhắn để làm việc mà không cần AI đoán ý. Việc có tác động vẫn qua bản nháp và nút xác nhận như khi nhắn bình thường; `/don` chỉ mở thẻ soạn đơn và không bao giờ tự gửi email (chỉ gửi khi bạn bấm «Xác nhận gửi»).

| Lệnh | Việc |
|---|---|
| `/hoi <câu hỏi>` | Tra quy chế và văn bản của Trường, có trích nguồn. |
| `/lich <giờ> [ngày] <việc>` | Bản nháp lịch/lời nhắc, ví dụ `/lich 14h30 ngày mai họp nhóm`; không ghi ngày thì lấy lần gần nhất của giờ đó. |
| `/dangky <mã lớp hoặc mã học phần…> [kỳ]` | Bản nháp đăng ký lớp (mã 6 số) hoặc học phần (ví dụ IT1110), ví dụ `/dangky 123456 IT1110 20261`. |
| `/huylop <mã lớp…>` | Bản nháp hủy lớp đã đăng ký. |
| `/tkb <mã lớp \| mã học phần> [kỳ] [thứ] [buổi]` | Tra lớp trong file thời khóa biểu của kỳ (`data/tkb/`), ví dụ `/tkb IT1110 20261 chiều`. Chỉ đọc; tối đa 15 lớp, lớp TN hiện kèm lớp chính. |
| `/tiendo` | CPA và tín chỉ tích lũy tính từ điểm đã lưu trong hồ sơ học tập; bảng quy đổi và quy tắc làm tròn đọc từ quy chế hiện hành trong kho, có trích Điều. Chỉ đọc; kho không có bảng thì từ chối, không đưa số. |
| `/don [loại đơn]` | Mở thẻ soạn đơn/email, ví dụ `/don xin bảo lưu`. |
| `/ketnoi` | Quản lý kết nối Google Calendar, Telegram, hộp thư. |
| `/trogiup` | Danh sách lệnh. |

`/skill <id> <yêu cầu>` gọi skill theo ID ở trang Skills; với skill có sẵn có lệnh riêng (`student-qa`, `personal-calendar`, `academic-registration`, `timetable-lookup`, `student-requests`, `academic-progress`, `connections`) nó chạy đúng lệnh đó. Lệnh không dùng trong cuộc trò chuyện của dự án. Các lệnh vẫn chạy khi dịch vụ AI hiểu yêu cầu lỗi. `timetable-lookup` và `academic-progress` hiện **chỉ** chạy bằng lệnh (`model_invocable=False`): chúng không có trong prompt hiểu ý định cho tới lần eval trả phí ở Đ2 (docs/skill_expansion_plan.md 2.4).

## Telegram: kết nối một lần

Bot cố định là **BK copilot — @bk_copilot_bot**. Chủ ứng dụng cấu hình token của đúng bot này trong `.env`: `TELEGRAM_BOT_TOKEN=<token do BotFather cấp>`, rồi khởi động lại app. App kiểm tra username qua Telegram và từ chối token thuộc bot khác. Người dùng không tạo bot, không nhập token. Token không đưa vào frontend hay lịch sử chat. `.env` đã được bỏ qua trong Git.

1. Người dùng bấm **Kết nối Telegram** trên đầu trang hoặc nhắn “kết nối Telegram”.
2. Bấm **Tạo liên kết kết nối**, mở bot cấu hình sẵn và bấm **Start**.
   Nếu Telegram chỉ gửi `/start` không kèm mã hoặc không hiện nút Start, bấm **Sao chép lệnh Start** trong app, dán nguyên lệnh vào cuộc trò chuyện @bk_copilot_bot và gửi. Mã đi kèm xác minh đúng phiên kết nối. Lấy liên kết lại trong cùng phiên 10 phút giữ nguyên mã; sau khi app khởi động lại hoặc hết hạn cần lấy lệnh mới. Bot không tự trả lời `/start`; quay lại app để kiểm tra kết nối.
3. Nhập Telegram User ID nếu đã biết; hoặc bấm **Đã bấm Start · Lấy ID / Kết nối** để app lấy ID từ chính lần Start đó. Kiểm tra ID và bấm **Lưu ID và kết nối**. App chỉ ghép cuộc chat riêng có đúng mã ngẫu nhiên, và kiểm tra ID nhập khớp người đã Start; không chấp nhận một ID tùy ý chưa xác thực.
4. Bấm **Gửi thử thông báo** để kiểm tra trên điện thoại. Nút **Xóa ID người nhận** chỉ ngắt người nhận, giữ token bot cố định và lịch đã lưu.

Lần đầu chốt lịch mà chưa kết nối, chatbot hướng dẫn rõ tên/username bot, bước Start và yêu cầu User ID. Ngoài hộp kết nối, người dùng có thể nhắn `ID: 123456789` ngay trong chat sau khi mở liên kết Start. App xác minh ID qua Telegram, lưu riêng và tự tiếp tục lịch đã chốt đang chờ; ID này không cần gửi tới mô hình AI để phân tích. Các lần sau dùng người nhận đã lưu.

Ví dụ: “Ngày mai 10h30 họp với thầy, nhắc trước 15 phút qua Telegram”. Chat hiện bảng và chờ “chốt lịch”, sau đó lưu `data/telegram-calendar.sqlite3`. Nếu chưa kết nối, lịch vẫn được lưu và chat đưa bước kết nối; hoàn tất rồi nhắn “tiếp tục”. Đọc/xóa lịch cá nhân bằng chat không cần kết nối Google. Xóa một buổi trong lịch lặp chỉ bỏ lần xuất hiện đó và hủy nhắc tương ứng; các tuần sau còn nguyên. Lịch được đưa vào đồ thị để kiểm tra trùng lịch.

**Phải giữ tiến trình ứng dụng local chạy và máy có mạng** để gửi nhắc. Có thể đóng tab chat, nhưng tắt app/tắt máy sẽ ngừng gửi; hiện chưa tự khởi động cùng Windows. Bộ nhắc kiểm tra khoảng mỗi 15 giây. Sau khi mở lại, nhắc bù sự kiện còn sắp diễn ra hoặc vừa bắt đầu trong 5 phút; không gửi dồn lịch đã qua lâu. Telegram trên điện thoại cần được phép hiện thông báo.

ID người nhận được lưu riêng trong `data/telegram-recipient.json` (User ID, chat ID, bot ID, username; không chứa token). Bản local hiện quản lý một hồ sơ/người nhận trên máy; chưa có tài khoản và phân tách lịch cho nhiều người dùng cùng một máy chủ. Token cũ trong `data/telegram-token.bin` được đọc tương thích qua DPAPI nếu chưa có token `.env`, và người nhận cũ được chuyển sang tệp riêng. Khi đổi sang bot khác, cần ghép người nhận lại. Ghép bot chưa hoàn tất hết hạn sau 10 phút hoặc mất khi khởi động lại app. Dùng bot riêng, không dùng đồng thời với webhook/ứng dụng khác đang nhận tin của bot.

Trạng thái mỗi lần nhắc được ghi bền trước khi gửi. Telegram từ chối rõ ràng có thể thử lại tối đa 5 lần; timeout hoặc kết quả không rõ được giữ `unknown` và không tự gửi lặp. Hộp kết nối hiển thị lỗi/số lần chưa rõ kết quả khi mở lại. Không bảo đảm gửi đúng một lần trong mọi trường hợp mất kết nối; hãy kiểm tra Telegram khi app báo kết quả chưa rõ.

`TELEGRAM_DELIVERY_VISIBILITY_ENABLED=false` theo mặc định. Khi bật trong bản cài local một người dùng, trang chat liệt kê các nhắc `unknown`, lỗi đủ 5 lần hoặc bị bỏ vì quá mốc 5 phút trong khoảng ngày hiển thị. Nút **Đã kiểm tra** chỉ ẩn lần nhắc đã đối chiếu khỏi danh sách; lịch sử gửi vẫn giữ nguyên và không có thao tác gửi lại.

Không phụ thuộc cờ đó, chat luôn báo **một lần** (dưới câu trả lời của lượt kế tiếp, ở bất kỳ cuộc chat nào) các nhắc 7 ngày gần nhất bị bỏ, lỗi đủ 5 lần hoặc chưa rõ đã tới, và lỗi Telegram hiện tại (báo lại khi lỗi đổi). Cơ chế: hook `turn_notices(state)` của skill, gọi bởi `TaskAgentCore.add_turn_notices` trong `serialize_session` (`app/core/chat/api.py`); các lần đã báo nằm ở bảng `chat_notices` của `data/telegram-calendar.sqlite3`.

Tài liệu API: [Telegram Bot API](https://core.telegram.org/bots/api). Kiểm thử mới: `python -m unittest discover -s tests -t . -p test_telegram_calendar.py -v` (trên Windows cần quyền dùng DPAPI của tài khoản hiện tại). Tất cả tin nhắn trong kiểm thử dùng API giả, không gửi tới tài khoản thật.

## Google Calendar (tùy chọn)

Thiết lập OAuth client một lần theo [hướng dẫn Google](google_calendar.md). Khi chưa kết nối, chat giữ tác vụ và hiển thị bước đăng nhập/cấp quyền ngay trong hội thoại. Sau khi Google chuyển về chat, tác vụ tự tiếp tục. Consent/login là thao tác của chủ tài khoản; không có cách bỏ qua bước cấp quyền này.

Thêm lịch trong chat trước hết tạo **bảng Markdown lịch tổng hợp** và chờ bạn nhắn **“chốt lịch”**. Sau đó kiểm tra Google hiện tại để ngăn trùng lịch rồi mới tạo/cập nhật, kèm popup/email reminder theo yêu cầu, nhóm/trạng thái và lịch lặp nếu có. ID tạo từ UUID tác vụ + vị trí sự kiện giúp gửi lại không tạo bản sao. Tiến trình ghi trước lần gửi đầu tiên; lỗi một phần chỉ thử lại những mục chưa thành công. Đọc lịch truy vấn lịch chính thực tế, gồm cả sự kiện tạo ngoài app. Xóa theo kết quả truy vấn thực tế; nếu có nhiều kết quả thì hỏi lại. Chỉ xóa tất cả khi người dùng yêu cầu rõ phạm vi. Xóa một mục trong danh sách lịch lặp xóa lần xuất hiện đó, không tự xóa cả chuỗi. ETag bảo vệ khi sự kiện đã bị thay đổi từ lần đọc; có thể cần đọc lại danh sách trước khi xóa. Thông báo trên điện thoại phụ thuộc ứng dụng Google Calendar, quyền và thiết lập thiết bị; app không bảo đảm điện thoại sẽ phát thông báo khi thiết bị chặn nó.

Khi yêu cầu rõ Google, lịch tạo bằng chat không tự sao chép vào lịch Telegram hay danh sách SQLite local; Google là nguồn dữ liệu cho các lệnh đọc/xóa Google trong chat. Những lịch local cũ cần gửi lên Google trước để xuất hiện khi đọc Google. Nhắc trên thiết bị do Google Calendar xử lý theo quyền/cài đặt thiết bị, không cần giữ tab local mở sau khi tạo thành công.

## HUST: app chọn lớp và đăng ký trên QLĐT, sinh viên chỉ đăng nhập và tích reCAPTCHA

**Thời khóa biểu:** đặt file thời khóa biểu của kỳ (“THỜI KHÓA BIỂU KỲ …”, .xlsx hoặc .csv) vào `data/tkb/`. App đọc file mới nhất theo tên cột (Mã_lớp, Mã_lớp_kèm, Mã_HP, Thứ, Thời_gian, BĐ, KT, Kíp, Tuần, Cần_TN, SLĐK, SL_Max, Loại_lớp, Ghi_chú, Mã_QL…). Mỗi dòng là một buổi; các dòng cùng Mã_lớp gộp thành một lớp. Cũng có thể dán các dòng copy từ Excel (kèm dòng tiêu đề) hoặc bảng lớp ở Bước 1 trên QLĐT vào chat.

**Chọn lớp:** nhắn “đăng ký lớp cho AC2010, AC2020” (có thể thêm khóa, ví dụ “mình K70S”). Với mỗi học phần, app chọn một lớp chính: LT+BT, hoặc BT khi LT/BT tách riêng (lịch của lớp LT đi kèm cũng được tính). Học phần cần TN thì chọn thêm một lớp TN. App bỏ lớp đã đủ chỗ, ưu tiên lớp có Ghi_chú nêu đúng khóa, rồi tìm tổ hợp không trùng lịch (so theo thứ, kíp, tiết BĐ–KT, tuần). Có thể nhắn thẳng mã lớp thay vì để app chọn.

**Đăng ký:** app hiện bảng lớp, chờ “chốt”, rồi mở QLĐT trong cửa sổ Chrome (hồ sơ riêng `data/hust-browser/`) và làm theo hướng dẫn đăng ký lớp 2026 của trường:
- Học tập → Đăng ký lớp học phần; kiểm tra kỳ trên tiêu đề khớp kỳ của thời khóa biểu;
- Bước 1: tìm từng mã lớp, tích ô, lớp TN trước. Cổng báo “Trùng thời khoá biểu”, “Chưa chọn đủ các lớp”… thì app bấm “Hủy thay đổi” và dừng;
- Bước 2: “Xác nhận đăng ký” → xem lại → “Xác nhận đăng ký”, rồi dừng ở hộp “Bạn chắc chắn muốn đăng ký?”.

**Phần của sinh viên:** đăng nhập Office 365 khi cổng hỏi, rồi nhắn “tiếp tục”; và tích reCAPTCHA “Tôi không phải là người máy”, rồi nhắn “tiếp tục”. App không giữ mật khẩu và không giải hay vượt reCAPTCHA. Chưa tích reCAPTCHA thì app không bấm gửi. Sau đó app bấm “Xác nhận” và đọc cột “KQ đăng ký” (Thành công, Hết chỗ…). Hủy lớp chạy tương tự: “Hủy” ở Bước 2 → “Yêu cầu hủy” → xác nhận → reCAPTCHA.

**Tìm phần tử trên trang:** theo chữ hiển thị trong hướng dẫn của trường, chỉ tính phần tử đang hiện. Phần tử nào không tìm thấy đúng một lần thì app dừng và báo bước đó, không bấm đoán. Trang thật sau đăng nhập chưa được thử; lần chạy thật đầu tiên cần sinh viên theo dõi. Test chạy trên trang mô phỏng `tests/fixtures/qldt_mock.html` bằng Chrome chạy ngầm.

**Đăng ký học phần:** hướng dẫn của trường không mô tả mục “Đăng ký học phần”, nên phần này chỉ trả danh sách mã và đường dẫn. Mã học phần/lớp phải xuất hiện trong nội dung người dùng hoặc tệp/ảnh; mã do mô hình tự sinh bị loại.

## Đồ thị riêng và kiểm tra trùng lịch

`data/private_graph.sqlite3` chứa nút/quan hệ riêng cho môn học, mã học phần/lớp, tín chỉ, tiên quyết, phòng, thời gian, lịch hẹn, học thêm, deadline và nhắc hẹn. Truy vấn quan hệ có cấu trúc phục vụ kiểm tra điều kiện; không gửi toàn bộ đồ thị sang nhà cung cấp AI. Đây là lớp đồ thị động local bổ sung cho hệ thống RAG tài liệu có sẵn, chưa phải pipeline Microsoft GraphRAG tự tái lập chỉ mục cho toàn bộ hồ sơ cá nhân.
Schema, nguồn dữ kiện, bất biến và cách kiểm tra/migration DB đồ thị được ghi tại [private_graph.md](private_graph.md).

Nhắn “ghi nhận…” kèm bảng điểm/điều kiện tiên quyết/TKB để lập bản dữ liệu và xác nhận trước khi lưu. Những trường chưa biết giữ null, không mặc định đã đạt môn hoặc không có tiên quyết. Đồ thị ghi nguồn `user-confirmed` hoặc `google-confirmed`; dữ liệu người dùng xác nhận chưa đồng nghĩa được nhà trường xác nhận. Tổng tín chỉ được kiểm tra sơ bộ bằng dữ liệu đã cung cấp và kiểm tra lại từ cổng khi đăng ký học phần.

Giờ tiết lấy từ bảng khung giờ lên lớp của CTT (tiết 1–14, `timeutil.PERIOD_TIMES`; chủ dự án chọn bảng này cho mọi tiết ngày 2026-12-08, thay bảng nhóm tiết cũ 06:45–09:20…): tiết 1–3 = 06:45–09:10; 4–6 = 09:20–11:45; 7–9 = 12:30–14:55; 10–12 = 15:05–17:30; 13–14 = 17:45–19:15. QLĐT đánh số tiết trong từng kíp, nên tiết 4–6 kíp chiều là tiết 10–12 và tiết 1–2 kíp tối là tiết 13–14. Tuần học của thời khóa biểu là tuần năm học (`config/school_calendar.yaml`, `app/core/school_calendar.py`): lớp đưa vào lịch bắt đầu ở buổi sắp tới, dừng ở buổi cuối, bỏ tuần không học và ngày nghỉ lễ. Kiểm tra giao nhau giữa lịch học/cá nhân, lịch lặp và các sự kiện Google hiện tại; giờ kết thúc bằng giờ bắt đầu lịch khác không tính trùng. Đề xuất khoảng giờ sau xung đột được đối chiếu các lịch đang có trong cửa sổ kiểm tra; lịch lặp không hạn được kiểm tra tối đa một năm. Sau khi bạn chọn giờ mới, kiểm tra lại trước khi gửi. Các quan hệ `TIÊN_QUYẾT_CỦA`, `TRÙNG_LỊCH_VỚI`, `DIỄN_RA_VÀO`, `SẮP_ĐẾN_HẠN` được lưu hoặc tính từ dữ liệu riêng.

## Ảnh, lưu trữ và giới hạn

OCR mặc định Tesseract `vie+eng` với `--psm 6` (đọc cả trang như một khối để mỗi dòng bảng giữ đủ cột), gọi từ PATH, `TESSERACT_CMD` hoặc `.tools/Tesseract/tesseract.exe`. Khi có model đọc ảnh, app hỏi sinh viên có muốn đọc lại bằng model đó không nếu Tesseract đọc kém: độ tin cậy trung bình dưới 85, hoặc từ 10% số từ trở lên có độ tin cậy dưới 70. Câu hỏi nói rõ model chạy trên Ollama của máy (ảnh không rời máy) hay là dịch vụ bên ngoài. Nếu chưa có OCR và cấu hình đủ `VISION_API_KEY`, `VISION_BASE_URL`, `VISION_MODEL`, ảnh sẽ gửi đến dịch vụ vision được cấu hình để đọc chữ; không dùng cấu hình DeepSeek text làm dịch vụ đọc ảnh mặc định. Ảnh thô không lưu; text OCR gắn với session và hết hạn sau một giờ. Không suy đoán chữ mờ. Chưa hỗ trợ PDF.

Hội thoại tác vụ/draft/receipt lưu SQLite `data/chat.sqlite3`; transcript UI lưu sessionStorage của tab để trở lại sau OAuth. `session_id`, `request_id` là UUID; cùng request_id chỉ thực hiện một lần. Không mở dịch vụ local ra mạng khi chưa thêm xác thực nhiều người dùng. Nếu tiến trình chết ngay giữa một thao tác, receipt đang chạy không tự lặp thao tác; yêu cầu “tiếp tục” để kiểm tra tiến trình. Chưa có scheduler tự đăng ký tại giờ mở cổng, tự tìm lớp thay thế, hay agent tổng quát điều khiển mọi ứng dụng.

Kiểm thử offline: `python -m unittest discover -s tests -t . -p test_chat_tasks.py -v`. Các thao tác Google/HUST trong kiểm thử được mô phỏng, không dùng tài khoản thật.

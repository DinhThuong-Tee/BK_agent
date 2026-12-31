# 01. Bài toán và lịch sử

[Về mục lục](00_muc_luc.md)

## 1. Vấn đề cần giải

Một sinh viên đại học phải xử lý nhiều việc rải rác:

| Khó khăn | Ví dụ | Hệ thống giúp thế nào |
|---|---|---|
| Quy chế dài, nhiều văn bản, sửa đổi liên tục | "Em K68 cần TOEIC bao nhiêu để tốt nghiệp?" | Tìm đúng đoạn, trả lời kèm nguồn |
| Quy định khác nhau theo khóa, hệ, chương trình | Luật của K65 không áp cho K70 | Ghi phạm vi áp dụng vào từng đoạn |
| Lịch học, lịch thi, việc riêng chồng chéo | Đặt lịch ôn bị trùng tiết | Đọc lịch thật, tính giờ trống |
| Đăng ký lớp phải thao tác nhiều bước trên cổng | Chọn tổ hợp lớp không trùng giờ | Xếp lớp, điền cổng, chờ người duyệt |
| Thủ tục giấy tờ | Đơn bảo lưu gửi cho ai? | Mẫu đơn và người nhận lấy từ bảng đã kiểm |
| Không biết phòng ở đâu | "D3-5 301 tầng mấy?" | Chỉ đường từ dữ liệu bản đồ trên máy |

Một chatbot thường chỉ giải được dòng đầu, và giải không đáng tin vì model không thuộc quy chế của trường. Vì vậy hệ
thống cần hai năng lực: **tra cứu có căn cứ** và **làm việc hộ có kiểm soát**.

## 2. Ràng buộc định hình thiết kế

Kiến trúc không sinh ra từ sở thích, nó sinh ra từ ràng buộc.

| Ràng buộc | Hệ quả trong thiết kế |
|---|---|
| Một người dùng, chạy trên máy cá nhân | SQLite thay cho cụm cơ sở dữ liệu; không có đăng nhập; chỉ nghe trên `127.0.0.1` |
| Dữ liệu tiếng Việt | Xử lý dấu, từ đồng nghĩa kiểu sinh viên; luật che thông tin riêng cho tên Việt |
| Ít tiền cho API | Tìm kiếm chạy tại máy; đo trước khi gọi model trả phí; trần token mỗi lượt |
| Model rẻ, có lúc trả JSON hỏng | Kiểm mọi đầu ra; sửa một lần; không tin model |
| Cổng đào tạo không có API | Phải dùng trình duyệt tự động (Playwright) |
| Hành động không hoàn tác được (đăng ký, gửi mail) | Duyệt từng lần, khóa nội dung bằng hash |
| Windows | DPAPI cho khóa, Windows job cho tiến trình con, luôn chạy Python với `-X utf8` |

## 3. Các giai đoạn phát triển

```mermaid
flowchart LR
    A[Chatbot quy chế<br/>GraphRAG] --> B[Thêm BM25, vector,<br/>trích dẫn]
    B --> C[Thêm skill: lịch, đăng ký,<br/>đơn, hồ sơ]
    C --> D[Tái cấu trúc skill,<br/>giao diện React]
    D --> E[Sao sang BK-Agent:<br/>app desktop]
    E --> F[Vòng agent thành<br/>đường chính]
    F --> G[MCP server,<br/>trí nhớ, guardrails]
    G --> H[Đo đạc, đánh giá,<br/>báo cáo đồ án]
```

### Giai đoạn 1: chatbot hỏi đáp (đến đầu 11/2026)

Bắt đầu bằng **GraphRAG** của Microsoft: model đọc tài liệu, trích ra thực thể và quan hệ, dựng thành đồ thị. Vấn đề
gặp ngay: đánh chỉ mục tốn tiền, truy vấn chậm (khoảng 20 giây), và câu trả lời tổng hợp **không chỉ ra được đoạn văn
nào làm căn cứ**. Vì vậy thêm một tầng tìm kiếm từ khóa luôn trả về nguồn.

### Giai đoạn 2: nhiều skill, mã rối dần

Mỗi tính năng mới thêm một nhánh `if` vào hàm chat và một cờ bật tắt. Review ngày 2026-11-18 dẫn tới kế hoạch làm lại:

- gỡ 11 cờ và lớp "manifest tin cậy" cũ;
- mỗi skill khai báo trong một file, gom bởi một registry;
- thay chuỗi `if` bằng bộ điều phối;
- thay giao diện HTML/JS thuần bằng React;
- giảm ngoại lệ import giữa các tầng từ 44 xuống 2;
- bỏ khóa toàn cục, mỗi phiên một khóa.

**Cách làm đáng học:** trước khi đập đi xây lại, họ ghi lại **hành vi hiện tại** bằng golden test (prompt, 26 ca điều
phối, tập route). Nhờ đó tái cấu trúc mà biết ngay mình có làm đổi hành vi không.

### Giai đoạn 3: BK-Agent (từ 2026-11-27)

Repo được clone sang `T:\BK-Agent` để làm thử hướng mới mà không phá bản đang chạy. Lộ trình: vỏ desktop, khay hệ
thống, hiện từng bước, nhiều nguồn model, agent làm đường chính, trí nhớ.

### Giai đoạn 4: agent thành đường chính (12/2026)

Đây là thay đổi lớn nhất: từ "code quyết định đi đâu" sang "model chọn công cụ". Phải đo ba lần mới đạt (xem chương
09). Chuỗi cũ được giữ một thời gian sau một cờ bật tắt để có đường lui, nay đã gỡ hẳn.

### Giai đoạn 5: MCP, trí nhớ, hoàn thiện

Công cụ được tách sang server MCP riêng, chia nhóm theo chủ đề (lúc đó 7, nay 8); thêm trí nhớ dài hạn, nén hội thoại, bộ lọc an toàn, câu hỏi
làm rõ giữa chừng.

## 4. Các quyết định lớn và lý do

| Quyết định | Phương án bị loại | Lý do |
|---|---|---|
| Fork sang repo mới | Sửa thẳng repo cũ | Giữ bản đang dùng được; vẫn lấy lại được bản sửa lỗi qua lịch sử git |
| Desktop bằng pywebview | Electron, viết lại giao diện native | Dùng lại React; WebView2 có sẵn trong Windows 11 |
| Không dùng agent framework cho vòng chính | LangGraph, OpenAI Agents SDK, Pydantic AI, CrewAI | Xem chương 02 mục 7 |
| Mọi việc ghi đều hỏi từng lần | Nút "luôn cho phép" | Một lần model hiểu sai là đủ mất chỗ lớp hoặc gửi nhầm thư |
| Không nhận lệnh qua chat ngoài | Bot Telegram nhận lệnh | Thêm một cửa vào là thêm một bề mặt tấn công |
| Bỏ hẳn Telegram (2026-12-19) | Giữ để nhắc lịch | Google Calendar đã nhắc được; bỏ được bot, worker, ghép nối |
| Chỉ giữ một lệnh `/hoi` | Mỗi việc một lệnh gạch chéo (lịch, đăng ký lớp…) | Đã có agent hiểu lời nói thường |
| Model lỗi thì báo, không tự đổi model khác | Danh sách dự phòng | Người dùng phải biết ai đã trả lời và dữ liệu đi đâu |

Bài học chung: **bỏ tính năng cũng là một kỹ năng**. Mỗi tính năng là code phải test, phải bảo trì và có thể hỏng.

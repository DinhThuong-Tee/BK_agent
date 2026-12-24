# 07. Hiệu năng, chi phí, vận hành

[Về mục lục](00_muc_luc.md)

Nguyên tắc chung của dự án: **đo trước, sửa sau, đo lại**.

## 1. Chi phí của agent

Mỗi bước, model nhận lại toàn bộ prompt và danh mục tool. Đo trên 82 câu quy chế (2026-12-19):

| | Chuỗi cũ | Vòng agent |
|---|---|---|
| Lần gọi model mỗi câu | 1,01 | 2,01 |
| Token mỗi câu | 10.314 | 28.943 |
| Thời gian trung vị | 5,38 s | 7,61 s |

Đổi lại là khả năng làm nhiều bước. Riêng danh mục 48 tool chiếm khoảng 6.900 token mỗi quyết định.

### Giảm chi phí (đo offline, không tốn tiền, 2026-12-16)

`scripts/measure_agent_turn_cost.py` chạy 8 lượt kịch bản với model giả và đếm token.

| Việc đã làm | Vì sao có tác dụng |
|---|---|
| Dựng phần ổn định của prompt một lần mỗi lượt | prompt giống từng byte, được cache |
| Xếp khóa JSON từ "cố định" đến "hay đổi" | phần đầu trùng lần trước |
| Kết quả đã đọc lại thì chỉ gửi một dòng | không gửi hai lần |
| Đọc lịch máy và Google song song | 0,6 s → 0,3 s trong test |
| Tool đọc độc lập chạy song song | bớt một lần gọi model ở câu hỏi gộp |

Kết quả: token prompt giảm 14,4%, token ngoài cache giảm 28,2%, số lần gọi model trung bình 3,0 → 2,75.

**Một điểm tinh tế:** viết thêm hướng dẫn `parallel` làm mỗi quyết định dài thêm 116 token. Tối ưu có lúc phải trả thêm
ở chỗ này để tiết kiệm nhiều hơn ở chỗ khác.

### Trần để không cháy tiền

8 bước, 120 giây, 180.000 token mỗi lượt. Endpoint không báo số token thì ước lượng (3 ký tự một token), "để trần không
bao giờ bị bỏ kiểm". Trước 2026-12-25 trần là 100.000: review chỉ ra mức đó không đủ cho đủ 8 bước, vòng dừng sau khoảng 6 quyết định.

## 2. Thời gian khởi động

Đo bằng `scripts/measure_desktop_startup.py`, `python -X importtime`:

- Trước: server sẵn sàng sau 3,55 s.
- Nguyên nhân: dựng chỉ mục BM25 (đọc hơn 2.000 tệp) ngay lúc import; nạp `openai`, `httpx`, `requests` dù chưa cần.
- Sửa: dựng chỉ mục ở luồng nền (có khóa để không dựng hai lần, không ai thấy chỉ mục dở); nạp thư viện ở lần dùng đầu.
- Sau: 0,97 s.
- Đánh đổi: dòng "đã kết nối · N đoạn" hiện muộn hơn khoảng 1,7 s.

Khái niệm cần nắm: **lazy loading** và **warm-up**.

## 3. Giao diện

| Vấn đề | Sửa | Kết quả |
|---|---|---|
| Tải cả các trang ít dùng | `React.lazy` | JS trang chat 349,97 → 271,72 kB |
| Lịch sử 300 lượt, gửi một câu mất 3,0 s | chỉ dựng 60 lượt cuối, `content-visibility`, `memo` | 0,34 s (đo trong jsdom) |

Các lỗi giao diện nhỏ mà thật:

- link trần dính ngoặc kép cong `“ ”` thành tên miền rác;
- phông Georgia thiếu chữ tiếng Việt dựng sẵn; chữ hoa giãn cách làm vỡ dấu;
- Windows tắt hiệu ứng thì WebView2 báo "giảm chuyển động", làm mất dấu hiệu "đang chạy" → tách công tắc riêng.

## 4. Nút Dừng

Yêu cầu: bấm là phản hồi ngay, nhưng **không bao giờ cắt ngang một thao tác ghi**.

- `progress.checkpoint()` chỉ đặt ở chỗ chưa ghi gì.
- Bước đọc chậm chạy qua `progress.interruptible`: cắt việc chờ trong khoảng 0,1 s, việc cũ chạy nốt trong thread riêng
  và bị bỏ kết quả.
- Lượt đã xong vài bước thì giữ lại để "tiếp tục".

## 5. Độ tin cậy với dịch vụ ngoài

| Dịch vụ | Cách đối phó |
|---|---|
| Model | thử lại một lần khi lỗi tạm thời; không đổi model |
| GraphRAG | hạn 45 s; lỗi không lộ ra client; hỏng thì câu trả lời vẫn từ BM25 |
| Vector | lỗi thì BM25 |
| Google | phân biệt "mất mạng" với "hết phiên"; không giữ khóa token trong lúc gọi mạng |
| Server MCP | cầu dao (circuit breaker), thử lại chỉ với yêu cầu idempotent |

**Cầu dao:** gọi lỗi liên tục thì tạm ngừng gọi một lúc, khỏi bắt mọi người chờ hết hạn.

## 6. Quan sát hệ thống

- **Bước trong chat:** người dùng thấy agent đang làm gì, mất bao lâu, bước nào lỗi. Tiêu đề chỉ có số lượng và tên văn
  bản, không bao giờ có nội dung lịch hay điểm.
- **Langfuse:** mỗi lượt một trace, mỗi cuộc trò chuyện một session. Lỗi đã gặp: FastAPI tự mở span cho mỗi request làm
  trace mất gốc từ lượt thứ hai. Quy tắc: tracing không bao giờ làm hỏng lượt chat; chỉ ghi toàn văn khi chạy trên
  localhost.
- **Log:** xoay vòng theo kích thước, che token. Lưu ý: log có hàng trăm lỗi gửi trace khi Langfuse tắt, và lỗi GraphRAG
  nằm trong đó hai tuần không ai thấy. **Log không ai đọc thì không phải là giám sát.**

## 7. Dữ liệu phình ra

`app/core/retention.py` chạy lúc khởi động và mỗi giờ: xoay log, xóa chữ tệp đính kèm hết hạn, dọn ảnh bản đồ (quá 30
ngày hoặc thư mục quá 100 MB, nhưng giữ ảnh mà tin nhắn 24 giờ qua còn trỏ tới). Lỗi đã thấy: tệp đính kèm hết hạn chỉ
bị xóa khi có người tải tệp mới lên.

## 8. Vận hành trên Windows

- Luôn chạy `python -X utf8`, nếu không tiếng Việt qua pipe bị lỗi.
- Cổng 8000 cố định; bận thì báo, không đổi. Cổng 80 là tùy chọn cho địa chỉ `bk-agent.localhost`.
- Lệnh chạy nền lâu không được dùng `&` kiểu mất theo dõi.
- Lệnh tốn phí (đánh chỉ mục, eval với model) chỉ chạy khi được phép.

# 02. Công nghệ và lý do chọn

[Về mục lục](00_muc_luc.md)

Mỗi mục theo cùng khuôn: **vấn đề** → **công nghệ giải quyết** → **vai trò trong dự án** → **cái giá phải trả**.

## 1. Ngôn ngữ

### Python (backend)

- **Vấn đề:** cần gọi model, xử lý văn bản, tính vector, điều khiển trình duyệt.
- **Vì sao Python:** hầu hết thư viện cho các việc đó có bản Python tốt nhất (openai, onnxruntime, graphrag, playwright).
- **Cái giá:** chạy chậm hơn ngôn ngữ biên dịch và kiểm kiểu lỏng. Dự án bù bằng Pydantic (kiểm kiểu lúc chạy), type
  hint và hơn ba nghìn test.

### TypeScript (giao diện)

- **Vấn đề:** JavaScript không báo lỗi kiểu cho tới khi người dùng bấm vào.
- **Vai trò:** kiểu của API được **sinh tự động** từ schema FastAPI (`npm run gen:api`). Server đổi trường mà giao diện
  chưa sửa thì `tsc` báo lỗi ngay lúc build.

## 2. Web server

### HTTP và API

Giao diện và server nói chuyện bằng HTTP + JSON, ngay cả khi ở cùng một máy. Lợi ích: cùng một server phục vụ cửa sổ
app, trình duyệt, script đánh giá và test.

### FastAPI + Pydantic

- **Vấn đề:** phải kiểm mọi dữ liệu vào; viết tay thì dài và dễ sót.
- **Giải:** khai báo một class, framework tự kiểm, tự trả lỗi 422, tự sinh tài liệu `/docs`.
- **Điểm đáng chú ý:** Pydantic được dùng cả để kiểm **đầu ra của model** (`Decision`, `Intent`, `ToolArguments`), với
  `extra='forbid'`: model thêm một trường lạ là bị từ chối.

### SSE (Server-Sent Events)

- **Vấn đề:** một lượt agent mất 5–60 giây. Màn hình đứng im thì người dùng tưởng treo.
- **Giải:** server đẩy dần các sự kiện qua một kết nối: `status`, `step`, `delta` (chữ mới), `final`.
- **Vì sao không WebSocket:** chỉ cần một chiều server → trình duyệt; SSE đơn giản hơn. Lệnh Dừng là một request
  riêng (`POST /v1/chat/stop`).

## 3. Vỏ desktop

### pywebview + WebView2

- **Vấn đề:** người dùng muốn một phần mềm, không muốn mở terminal rồi gõ địa chỉ.
- **Phương án bỏ:** Electron (mang theo cả trình duyệt, nặng); viết giao diện native (làm lại từ đầu).
- **Cái giá:** cửa sổ nhúng có giới hạn. Google **chặn đăng nhập trong cửa sổ nhúng**, nên phải mở trình duyệt hệ thống
  rồi chuyển kết quả về (`app/core/oauth/handoff.py`). Tải tệp và link ngoài cũng phải xử lý riêng (`desktop/bridge.py`).

### pystray, mutex, Windows job

- Khay hệ thống để app chạy nền.
- **Mutex có tên** để chỉ chạy một bản: hai bản cùng ghi một file SQLite và tranh cổng.
- **Windows job object** để tiến trình con (Ollama, server MCP) tự tắt khi app tắt, kể cả app bị đóng đột ngột.

## 4. Lưu trữ

### SQLite

- **Vấn đề:** cần lưu chat, lịch, hồ sơ mà người dùng không phải cài server cơ sở dữ liệu.
- **Giải:** cơ sở dữ liệu nằm trong một file, đi kèm Python, có giao dịch (transaction).
- **Kỹ thuật:** `INSERT OR IGNORE` để giành quyền xử lý một yêu cầu; **migration đánh số** để đổi cấu trúc bảng mà
  không mất dữ liệu cũ (`app/db/migrations/`).

### PostgreSQL (tùy chọn)

Có thể cấu hình cho lịch sử chat. Cái giá là mọi thao tác chat phải viết hai nhánh.

### Parquet và LanceDB

GraphRAG lưu bảng thực thể, quan hệ dạng Parquet và vector trong LanceDB, đều trong `output/`.

## 5. Mô hình ngôn ngữ

### Chuẩn API kiểu OpenAI

- **Vấn đề:** mỗi nhà cung cấp một kiểu API thì phải viết nhiều lần.
- **Giải:** dùng một chuẩn mà nhiều nơi hỗ trợ, kể cả Ollama trên máy. Đổi nhà cung cấp chỉ là đổi địa chỉ, tên model
  và khóa.
- **Cái giá:** "tương thích" không có nghĩa là giống hệt. Ví dụ DeepSeek chỉ nhận `response_format=json_object`; vài
  người bán lại bỏ qua tùy chọn tắt "thinking".

### Vì sao dùng JSON tự quy ước thay cho function calling gốc

Vòng agent yêu cầu model trả `{"tool": ..., "arguments": ...}`. Lý do ghi trong kế hoạch: model nhỏ chạy bằng Ollama
và một số người bán lại DeepSeek gọi tool gốc chưa ổn định. JSON thì model nào cũng viết được, và code kiểm bằng
Pydantic.

### Ollama

- **Vai trò:** chạy model tại máy cho người không muốn gửi dữ liệu ra ngoài hoặc không có khóa.
- **Quyết định:** chỉ tải khi người dùng bấm nút (bản standalone vào `data/ollama`), vì nó rất nặng.

## 6. Tìm kiếm

| Công nghệ | Vấn đề giải | Điểm yếu |
|---|---|---|
| BM25 (tự viết) | tìm theo từ, nhanh, miễn phí, giải thích được | hỏi khác chữ thì trượt |
| Embedding `multilingual-e5-small` + ONNX Runtime | tìm theo nghĩa, chạy CPU, miễn phí | phải dựng kho vector; khó giải thích vì sao trúng |
| RRF | gộp hai bảng xếp hạng | không dùng được độ lớn của điểm |
| GraphRAG | câu hỏi cần nối nhiều văn bản | tốn phí, chậm, phụ thuộc model embedding lúc đánh chỉ mục |

Chi tiết ở chương 04.

## 7. Vì sao tự viết vòng agent

Dự án đã đọc mã nguồn của nhiều framework rồi mới quyết định ([framework_reuse.md](../framework_reuse.md)):

| Framework | Lý do không đưa vào vòng chính |
|---|---|
| LangGraph | `interrupt()` chạy lại cả node khi tiếp tục. Nếu trong node có bước "gửi đăng ký" thì nó gửi hai lần |
| OpenAI Agents SDK, Pydantic AI | cần `openai` 3.x và chạy async, trong khi dự án ghim 2.x và chạy đồng bộ |
| LlamaIndex, Haystack, DSPy | không giải được lỗi đang có (kiểm trích dẫn) |
| browser-use | cho model viết code, có shell, tự chấp nhận hộp thoại: trái chính sách an toàn |
| CrewAI, AutoGen… (đa agent) | tốn thêm lời gọi model mà không giải vấn đề nào |

Thay vào đó, họ **chép ý tưởng nhỏ** (trần token, sửa JSON một lần, duyệt theo hash) vào code của mình.

**Bài học:** framework giúp đi nhanh lúc đầu, nhưng khi có yêu cầu nghiêm ngặt (không được làm hai lần), bạn phải hiểu
chính xác nó làm gì. `requirements.txt` vẫn còn `deepagents`/`langgraph` cho một đường phụ (skill người dùng, mặc định
tắt).

## 8. Kết nối ngoài

| Công nghệ | Vai trò | Lưu ý |
|---|---|---|
| OAuth 2.0 | xin quyền Calendar, Gmail mà không biết mật khẩu | địa chỉ quay về ghi cứng cổng 8000 |
| Google Calendar API | đọc, ghi, nhắc lịch | ID ổn định + `If-Match` để gửi lại không tạo trùng |
| Gmail API | gửi thư từ hộp thư của chính sinh viên | Outlook đã bỏ |
| Playwright | điều khiển Chrome để đọc cổng và đăng ký | cửa sổ hiện ra cho người dùng tự đăng nhập, app không giữ mật khẩu |

## 9. MCP

Giao thức JSON-RPC để agent liệt kê và gọi công cụ. Server được **tự viết** trên FastAPI (không dùng FastMCP) để nắm
rõ từng bước. Chi tiết ở chương 06.

## 10. An toàn và vận hành

| Công nghệ | Vai trò |
|---|---|
| DPAPI (Windows) | mã hóa khóa API và token theo tài khoản Windows |
| WASI trên wasmtime | chạy script lạ: không mạng, không biến môi trường, 256 MB, tối đa 30 giây |
| Langfuse (Docker, localhost) | xem từng lời gọi model, từng bước tool |
| pytest, vitest | test backend và giao diện |
| vulture | tìm code không ai dùng |

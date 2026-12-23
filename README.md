# BK-Agent

Trợ lý cá nhân cho sinh viên Đại học Bách khoa Hà Nội, chạy như một app desktop trên Windows. Bạn gõ yêu cầu bằng
tiếng Việt; agent tự chọn công cụ, làm nhiều bước, và hỏi bạn trước mọi việc có hậu quả.

| Bạn gõ | BK-Agent làm |
|---|---|
| "Điều kiện xét tốt nghiệp là gì?" | Tra quy chế, trả lời kèm trích dẫn nguồn |
| "Nhắc tôi nộp bài 9h sáng mai" | Lập bản nháp lịch, chờ bạn duyệt rồi mới lưu |
| "Tìm 3 buổi rảnh tuần này để ôn thi" | Đọc lịch của bạn, tính giờ trống, lập bản nháp |
| "Đường tới D9" | Chỉ đường đi bộ trong khu Bách khoa |
| "Soạn đơn xin bảo lưu" | Mở thẻ đơn theo mẫu; mail chỉ gửi khi bạn xác nhận |

## Tính năng

- **Hỏi đáp quy chế:** BM25 kết hợp vector E5 chạy trên máy, thêm GraphRAG local cho câu cần liên kết nhiều nơi.
  Câu hỏi quan hệ hoặc tổng quan dùng GraphRAG local/global để tìm các ý cần nói, rồi tìm đoạn văn bản cho từng ý (cần
  chỉ mục đồ thị). Câu trả lời luôn dẫn nguồn; không tìm được nguồn thì từ chối trả lời.
- **Lịch cá nhân:** đọc, tìm giờ rảnh, lập bản nháp, chép lên Google Calendar để được nhắc, xuất tệp `.ics`.
- **Học tập:** tra thời khóa biểu, xem điểm và tiến độ trên cổng QLĐT, chuẩn bị đăng ký và hủy lớp.
- **Đơn từ, tài liệu, dự án học tập:** mẫu đơn và thủ tục, đọc ảnh và tệp đính kèm, hỏi đáp trên tài liệu của bạn.
- **MCP:** 37 công cụ chia 7 nhóm, dùng được từ agent ngoài như Claude Code. Quyền cho agent ngoài mặc định tắt.

## Yêu cầu

- Windows (cửa sổ app dùng WebView2)
- Python 3.13
- Node.js 20 và npm, để build giao diện
- Một mô hình ngôn ngữ: khóa API của một nhà cung cấp tương thích OpenAI, hoặc Ollama chạy trên máy
- Google Chrome, nếu dùng các chức năng đọc cổng đào tạo

## Cài đặt

Chạy trong PowerShell tại thư mục gốc của repo.

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-embedding.txt

cd web
npm install
npm run build
cd ..
```

Chưa build giao diện thì mọi trang trả lỗi 503.

### Mô hình embedding (nên cài)

Tìm kiếm theo ý nghĩa dùng `multilingual-e5-small`, app không tự tải. Tải một lần, khoảng 470 MB:

```powershell
.\.venv\Scripts\hf.exe download intfloat/multilingual-e5-small `
  onnx/model.onnx onnx/tokenizer.json onnx/config.json onnx/special_tokens_map.json onnx/tokenizer_config.json `
  --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 `
  --local-dir .cache\embeddings\models\multilingual-e5-small\614241f622f53c4eeff9890bdc4f31cfecc418b3
```

Không có mô hình này, app vẫn chạy và chỉ tìm bằng BM25. Chỉ mục vector tự dựng ở luồng nền.

## Chạy

```powershell
.\.venv\Scripts\python.exe -X utf8 bk_agent.py
```

Đóng cửa sổ thì app thu xuống khay hệ thống và vẫn nhắc lịch; chọn "Thoát hẳn" ở khay để tắt. Lần đầu, mở trang
**Cài đặt model** trong app để thêm mô hình và khóa API (khóa được lưu mã hóa). Dùng mô hình trên đám mây có thể
tốn phí theo nhà cung cấp.

Tạo lối tắt trên Desktop và Start Menu:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts
```

Chỉ chạy server, không mở cửa sổ:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --port 8000
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server      # cửa sổ PowerShell thứ hai
```

Giao diện ở <http://127.0.0.1:8000>, tài liệu API ở <http://127.0.0.1:8000/docs>. Vòng agent cần server MCP để đọc dữ
liệu; khi mở tay như trên, đặt cùng một biến `MCP_APP_KEY` cho cả hai tiến trình.

Cổng 8000 (app) và 8001 (MCP) là cố định. Đừng chạy cùng lúc với app BK-Copilot cũ.

## Cấu hình

Cấu hình tùy chọn nằm trong `.env`; xem từng biến trong [.env.example](.env.example). Các phần thiết lập riêng:

- [Google Calendar](docs/google_calendar.md)
- [Gửi mail sinh viên](docs/student_mail.md) (mặc định tắt)
- [Lưu lịch sử chat bằng PostgreSQL](docs/postgresql_chat.md) (mặc định SQLite)
- [Theo dõi lời gọi mô hình bằng Langfuse](docs/tracing.md)

## An toàn và dữ liệu

- Ghi lịch, đăng ký hoặc hủy lớp, gửi mail và ghi lên Google đều hỏi duyệt mỗi lần.
- Không công cụ agent nào gửi được mail, và agent không có công cụ chạy lệnh shell.
- Dữ liệu cá nhân lưu trên máy. Nội dung cần để trả lời được gửi tới nhà cung cấp mô hình bạn chọn.
- Server chỉ nghe trên chính máy bạn (`127.0.0.1`).
- Câu trả lời quy chế dựa trên nguồn chính thức `*.hust.edu.vn`; hãy mở nguồn kèm theo để tự kiểm.

## Cấu trúc thư mục

```
bk_agent.py, desktop/   Vỏ cửa sổ và khay hệ thống
app/core/               Lõi: chat, vòng agent, bản nháp và xác nhận, mô hình, trí nhớ
app/skill_runtime/      Code của từng skill
skills/                 Mô tả bằng chữ của 14 skill (SKILL.md)
mcp_servers/            Server công cụ MCP
web/                    Giao diện React + Vite
input/                  Kho văn bản quy chế đã cắt đoạn (sinh tự động, không sửa tay)
scripts/, config/       Dựng kho văn bản, đánh chỉ mục, đánh giá
tests/, evals/          Kiểm thử và bộ câu hỏi đo chất lượng
docs/                   Tài liệu
```

## Kiểm thử

```powershell
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests mcp_servers
cd web; npm test
```

**Chú ý chi phí:** `graphrag index`, `scripts/index_entities.py` (trừ `--dry-run`), `scripts/repair_index.py --execute`,
`scripts/embed_existing_index.py --execute` và mọi `scripts/eval_*` có `--with-model` gọi API trả phí.

## Đọc tiếp

- [Kiến trúc đang chạy](docs/current_architecture.md)
- [Server MCP](mcp_servers/README.md)
- [Danh sách skill và cách tổ chức](skills/README.md)
- [Kho văn bản đầu vào](docs/input_guide.md) và [quy trình sửa chỉ mục](docs/index_repair.md)
- [Việc còn lại](docs/remaining_work.md)
- [Thiết kế đích](docs/student_ai_agent_architecture.md) (chưa triển khai)

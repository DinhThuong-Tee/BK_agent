# Student Advisory RAG

## Kiến trúc hiện tại của BK-Copilot

Ứng dụng dùng FastAPI và giao diện React + Vite trong `web/`. Truy xuất quy chế là
BM25 cộng vector E5 cục bộ (RRF), luôn trích nguồn; GraphRAG được thêm khi bộ định
tuyến thấy cần. Mỗi skill của ứng dụng khai báo trong `skills/<skill>/skill.py`.
Chat có thể dùng SQLite hoặc PostgreSQL; các kho lịch, skill và hồ sơ cá nhân chưa hợp nhất.

- [Kiến trúc và sơ đồ luồng đang chạy](docs/current_architecture.md)
- [Cách thêm skill và phân biệt ba kho skill](docs/local_skills.md)
- [Lịch cá nhân trong chat](docs/local_planner.md)
- [Việc còn lại](docs/remaining_work.md)
- [Thiết kế đích, không phải mô tả phần đã triển khai](docs/student_ai_agent_architecture.md)

Sau kiểm tra chất lượng index, dùng [quy trình sửa có quality gate](docs/index_repair.md)
thay cho CLI indexing trực tiếp; mặc định lập kế hoạch offline, không gọi API.

Agent nhiều bước và lệnh indexing đầy đủ với cấu hình XAH hiện tại:
[docs/agent_runtime.md](docs/agent_runtime.md). Các lệnh `index_entities.py` bên dưới
chỉ áp dụng cho cấu hình extraction-only cũ.

Giao diện chính hiện là **BK-Copilot** tại `/`: hỏi đáp, lệnh lịch cá nhân và tạo bản nháp đơn/email đều bắt đầu trong chat.
Chat cũng hỗ trợ lịch Google, nhập ảnh hoặc văn bản, quản lý đồ thị cá nhân và chuẩn bị đăng ký/hủy lớp bằng Playwright.
Lịch mới được kiểm tra xung đột, trình bày thành bảng và chờ bạn xác nhận trước khi lưu/gửi.
Đăng nhập chỉ thực hiện trong cửa sổ trình duyệt. Xem [cách dùng và phần HUST chưa xác minh](docs/chat_agent.md) cùng [hướng dẫn Google Calendar](docs/google_calendar.md).

Chatbot tư vấn sinh viên chạy trên FastAPI. Hệ thống kết hợp:

- **Microsoft GraphRAG** cho những câu hỏi cần liên kết thông tin trong đồ thị tri thức.
- **LinearRAG-style retrieval** (BM25 + mở rộng qua thực thể) để tìm nhanh các đoạn tài liệu và luôn trả về nguồn trích dẫn.
- **DeepSeek** để trích xuất đồ thị và tổng hợp câu trả lời từ ngữ cảnh truy xuất. Cấu hình indexing hiện chưa tạo embedding.

## Chạy web chatbot

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --port 8000
```

Mở http://127.0.0.1:8000 để dùng giao diện chat. API tương tác có tại http://127.0.0.1:8000/docs.

Muốn lưu lịch sử hội thoại vào PostgreSQL, xem [hướng dẫn tạo database và kết nối](docs/postgresql_chat.md).

Chế độ truy xuất luôn là `auto`: bộ định tuyến tự chọn chỉ BM25 hay thêm GraphRAG cho từng câu; trường `mode` gửi lên bị bỏ qua. Mỗi câu trả lời hiển thị các nguồn có thể mở rộng để kiểm tra.

## Biến môi trường

Lưu các khóa trong `.env`, không đưa vào mã nguồn hoặc chat:

```dotenv
DEEPSEEK_API_KEY=...
DEEPSEEK_BASE_URL=https://...
DEEPSEEK_MODEL=deepseek-v4-flash
GEMINI_API_KEY=...
```

## Trích xuất thực thể và quan hệ

`settings.yaml` hiện dùng `deepseek-chat` và các biến `deepseek_api_key`,
`deepseek_base_url` trong `.env`. Pipeline chỉ trích xuất thực thể và quan hệ,
chưa tạo embedding hoặc báo cáo cộng đồng. Bộ input v4 chia theo 33 nhóm và
đóng gói theo cặp topic–nguồn: `input/kb_<topic>__<source_id>_<NN>.md`.
Ghi chú archive dùng `__thamkhao_`; mọi file tối đa 640 token. PDF/HTML gốc và
hash nằm trong `data/corpus_sources/<source_id>/`, bản biên tập ở
`data/corpus_updates/<source_id>/`. Hướng dẫn tại [docs/input_guide.md](docs/input_guide.md).

Kiểm tra offline trước khi index:

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/rebuild_input.py
.\.venv\Scripts\python.exe -X utf8 -m unittest tests.corpus.test_corpus tests.corpus.test_corpus_coverage_gate
.\.venv\Scripts\python.exe -X utf8 scripts/check_corpus_coverage.py
```

`check_corpus_coverage.py` ghi `reports/corpus_gate.json` và trả mã khác 0 khi
nguồn ưu tiên còn thiếu hoặc câu hỏi kiểm tra không tìm thấy nguồn trong top-5.
Sau khi kiểm tra bản dựng, chạy `scripts/rebuild_input.py --publish` để cập nhật `input/`.

Prompt v3 và [định nghĩa thực thể](config/entity_schema.json) gồm 13 loại thực thể,
12 nhãn quan hệ có kiểm tra, giữ riêng phạm vi khóa/kỳ/phiên bản và mức kiểm chứng.

Kiểm tra toàn bộ bước đọc/chia đoạn, không gọi API trích xuất:

```powershell
.\.venv\Scripts\python.exe scripts/index_entities.py --root . --dry-run
```

Chạy thử trên 3 file đại diện đã chọn trong `data/input_samples.json`:

```powershell
.\.venv\Scripts\python.exe scripts/index_entities.py --root . --sample
```

Chạy toàn bộ tài liệu:

```powershell
.\.venv\Scripts\python.exe scripts/index_entities.py --root .
```

Công cụ kiểm tra phản hồi trước khi đưa vào parser: từ chối phản hồi rỗng,
hết token, sai loại/định dạng hoặc quan hệ có đầu mút không tồn tại. Một phản hồi
không hợp lệ được thử sửa một lần với yêu cầu mới để tránh lấy lại cache lỗi.
Trước khi gọi lại API, công cụ sửa tại máy các lỗi trình bày có thể xác định chắc
chắn như code fence, thiếu dấu đóng ngoặc trên bản ghi đầy đủ, dấu phân cách cuối
và tên khác nhau ở khoảng trắng/dấu ngoặc kép. Không tự tạo thực thể, bỏ quan hệ
hoặc coi phản hồi bị hết token là đầy đủ.
Đoạn không có thực thể bị đánh dấu cần kiểm tra thủ công, không buộc model bịa dữ liệu.
Lỗi kết nối sử dụng cơ chế retry trong cấu hình GraphRAG.

Mặc định chạy 2 đoạn đồng thời bằng asyncio; dùng `--workers 1` nếu nhà cung cấp
giới hạn tải, hoặc tăng tối đa `--workers 4` nếu dịch vụ đáp ứng được. Thời gian
thực tế vẫn phụ thuộc API và các lần retry, không bảo đảm nhanh gấp đôi.

Bước tổng hợp mô tả mặc định thực hiện tại máy: giữ nguyên các mô tả nguồn khác
nhau, chỉ loại phần trùng chính xác; không gọi LLM để viết lại. Cách này giữ các
điều kiện khác khóa/năm nhưng mô tả có thể dài hơn 200 từ. Thêm `--llm-summaries`
để dùng lại prompt tóm tắt bằng model với giới hạn 200 từ.

Mỗi lần chạy ghi vào thư mục mới `output_runs/sample-...` hoặc `output_runs/full-...`,
giữ nguyên chỉ mục cũ trong `output/`. Báo cáo nằm ở `quality_report.json` và
`chunk_coverage.csv` trong thư mục kết quả. Mã thoát khác 0 nếu workflow lỗi,
phản hồi vẫn hỏng sau khi thử sửa hoặc kiểm tra độ bao phủ/liên kết không đạt.
`passed: true` chỉ xác nhận định dạng và độ bao phủ, không phải độ chính xác ngữ nghĩa.
Từng lần thử được lưu ngay vào `attempts.jsonl`, kể cả khi lượt chạy chưa hoàn tất.
Chưa tự đưa kết quả mới vào chatbot; cấu hình trích xuất này chưa đủ cho truy vấn GraphRAG đầy đủ.

Cache v3 nằm tại `cache/extraction_v3`; cache và index phiên bản cũ được giữ riêng.
Yêu cầu tắt thinking được gửi qua `extra_body.thinking.type: disabled`, nhưng
gateway có thể vẫn trả reasoning; cần kiểm tra metadata phản hồi thay vì giả định đã tắt.
Tham số này theo [tài liệu DeepSeek](https://api-docs.deepseek.com/guides/thinking_mode/).

Lệnh `graphrag.exe index` vẫn đọc cấu hình mới nhưng không cài bước kiểm tra/thử sửa
phản hồi của công cụ Python và vẫn ghi vào `output/`; nên dùng công cụ bên trên.

Công cụ Python đặt UTF-8 cho console và file log để in được lỗi tiếng Việt trên
Windows. Nếu gặp HTTP 503 từ TongKhoAPI, đây là lỗi dịch vụ API; lỗi vẫn được ghi
trong báo cáo với loại exception và HTTP status. Cache các phản hồi đã nhận được
giữ lại khi chạy lại. Thay đổi mã chỉ áp dụng sau khi khởi động lại công cụ.

## Gọi API

```powershell
Invoke-RestMethod http://127.0.0.1:8000/v1/chat -Method POST -ContentType 'application/json' -Body '{"question":"Điều kiện xét tốt nghiệp là gì?"}'
```

Phản hồi gồm `answer`, `citations`, trạng thái từng tầng truy xuất trong `retrieval`, và `generated_by`.

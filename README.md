# BK-Agent

**Xây dựng tác tử hỗ trợ đa tác vụ cho sinh viên**, đồ án tốt nghiệp ngành Khoa học máy tính, Đại học Bách khoa Hà Nội.
Sinh viên thực hiện: Đinh Văn Thượng. Giảng viên hướng dẫn: TS. Trần Việt Trung.

BK-Agent là một tác tử (agent) chạy trên máy tính cá nhân. Agent trả lời câu hỏi về quy chế kèm trích dẫn nguồn và hỗ trợ
các tác vụ học vụ như lịch cá nhân, soạn đơn, đăng ký học phần. Mọi hành động có tác động ra bên ngoài đều phải được
người dùng xác nhận.

| Bạn nhắn | BK-Agent làm |
|---|---|
| "Điều kiện xét tốt nghiệp là gì?" | Tra quy chế, trả lời kèm nguồn |
| "GPA kỳ vừa rồi của mình là bao nhiêu?" | Đọc cổng đào tạo trong cửa sổ Chrome bạn đã đăng nhập |
| "Tìm 3 buổi tối trống tuần sau để ôn thi" | Đọc lịch, tính giờ trống, lập bản nháp chờ duyệt |
| "Xếp giúp mình các lớp này không trùng giờ" | Đưa ra các phương án thời khóa biểu |
| "Soạn đơn xin bảo lưu" | Mở mẫu đơn để bạn điền; email chỉ gửi khi bạn xác nhận |
| "Chỉ đường tới D9" | Chỉ đường đi bộ trong khu Bách khoa |

Hệ thống là ứng dụng cá nhân, phục vụ một người dùng trên một máy, và không phải sản phẩm chính thức của Đại học. Các câu
trả lời về quy chế đều dẫn nguồn để người dùng kiểm tra, không thay thế văn bản gốc.

## Mục lục

- [Đóng góp chính](#đóng-góp-chính)
- [Tính năng](#tính-năng)
- [Cách hoạt động](#cách-hoạt-động)
- [Cài đặt](#cài-đặt)
- [Chạy ứng dụng](#chạy-ứng-dụng)
- [Cấu hình](#cấu-hình)
- [An toàn và dữ liệu](#an-toàn-và-dữ-liệu)
- [Cấu trúc thư mục](#cấu-trúc-thư-mục)
- [Kiểm thử và đánh giá](#kiểm-thử-và-đánh-giá)
- [Hạn chế](#hạn-chế)
- [Hướng phát triển](#hướng-phát-triển)
- [Lỗi thường gặp](#lỗi-thường-gặp)
- [Đọc tiếp](#đọc-tiếp)

## Đóng góp chính

- **Kho ngữ liệu quy chế có kiểm chứng:** 2.344 tệp từ nguồn chính thức của Đại học, có đối chiếu với bản gốc và kiểm tra
  độ phủ tự động.
- **Bộ truy hồi bốn chế độ có trích dẫn nguồn:** truy hồi cơ bản, hybrid search và hai chế độ GraphRAG (local, global).
- **Kiến trúc trợ lý an toàn:** vòng lặp tác tử tự viết, dùng công cụ của một máy chủ MCP riêng; hành động ra bên ngoài
  phải qua bước xác nhận bắt buộc.
- **Quy trình đánh giá định lượng:** LLM judge đối chiếu với điểm chấm tay, bootstrap CI, McNemar test và Holm correction.

## Tính năng

- **Hỏi đáp quy chế:** tìm trong kho văn bản của Trường và trả lời kèm trích dẫn. Không tìm thấy căn cứ thì nói chưa có
  thông tin, không đoán.
- **Lịch cá nhân:** đọc lịch, tìm giờ trống, thêm, sửa, xóa, lập kế hoạch ôn thi, xuất tệp `.ics`. Lời nhắc do Google
  Calendar gửi, nên cần kết nối Google nếu muốn được nhắc.
- **Học tập:** tra thời khóa biểu, xem GPA, CPA và điểm từng môn, xếp lớp không trùng giờ, đăng ký hoặc hủy lớp.
- **Đơn từ và email:** chọn mẫu đơn, xem trước, gửi qua Gmail của bạn sau khi xác nhận (mặc định tắt).
- **Tài liệu:** đọc ảnh và tệp đính kèm, hỏi đáp trên tài liệu của từng dự án học tập.
- **Mở rộng:** cài thêm skill (ZIP hoặc `SKILL.md`, kể cả skill chia sẻ trên mạng), hoặc cho agent khác (như Claude Code) dùng 37 công cụ MCP của app.

## Cách hoạt động

```mermaid
flowchart TD
    U[Tin nhắn] --> F{Xử lý nhanh?}
    F -->|chào hỏi, /hoi, dự án| A[Trả lời]
    F -->|còn lại| D[Agent chọn bước kế tiếp]
    D -->|đọc dữ liệu| T[Công cụ đọc]
    T --> D
    D -->|thiếu thông tin| Q[Thẻ câu hỏi]
    D -->|đủ thông tin| A
    D -->|việc có hậu quả| N[Bản nháp]
    N --> C{Bạn duyệt?}
    C -->|Cho phép một lần| E[Kiểm tra lại, thực hiện, lưu biên nhận]
    C -->|Từ chối| X[Không làm gì]
```

- **Vòng lặp tác tử** tự viết, không dùng framework, có giới hạn cứng về số bước, thời gian và token mỗi lượt.
- **Hành động ra bên ngoài** đi theo chu trình bản nháp → xác nhận → kiểm tra lại → thực hiện → biên nhận.
- **Skill và công cụ tách riêng:** `skills/` mô tả khi nào dùng, `mcp_servers/` và `app/skill_runtime/` chứa mã.

Bộ định tuyến truy vấn chọn một trong bốn chế độ tìm quy chế:

| Chế độ | Cách tìm | Dùng cho |
|---|---|---|
| Truy hồi cơ bản | BM25, đồ thị thực thể và vector E5, gộp bằng RRF | Câu tra cứu cụ thể |
| Hybrid search | Truy hồi cơ bản, thêm GraphRAG local search | Câu cần liên kết nhiều ý |
| Local search | GraphRAG tìm quanh một đối tượng, rồi tìm đoạn văn bản cho từng ý | Câu về mối quan hệ |
| Global search | GraphRAG tổng hợp toàn bộ, rồi tìm đoạn văn bản cho từng ý | Câu tổng quan |

"Hybrid search" ở đây là truy hồi cơ bản ghép GraphRAG, khác với nghĩa phổ biến là ghép BM25 với vector.

## Cài đặt

### Cần có

| Thành phần | Ghi chú |
|---|---|
| Windows | Cửa sổ app dùng WebView2 |
| Python 3.13 | |
| Node.js 20 và npm | Để build giao diện |
| Một mô hình ngôn ngữ | Khóa API tương thích OpenAI, hoặc Ollama chạy trên máy |
| Google Chrome | Chỉ khi dùng chức năng đọc cổng đào tạo |
| Tesseract | Tùy chọn, để đọc chữ trong ảnh ngay trên máy |

### Các bước

Chạy trong PowerShell tại thư mục gốc của repo:

```powershell
# 1. Thư viện Python
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-embedding.txt

# 2. Giao diện (chưa build thì mọi trang trả lỗi 503)
cd web
npm install
npm run build
cd ..

# 3. Mô hình embedding, khoảng 470 MB (nên cài)
.\.venv\Scripts\hf.exe download intfloat/multilingual-e5-small `
  onnx/model.onnx onnx/tokenizer.json onnx/config.json onnx/special_tokens_map.json onnx/tokenizer_config.json `
  --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 `
  --local-dir .cache\embeddings\models\multilingual-e5-small\614241f622f53c4eeff9890bdc4f31cfecc418b3
```

Bỏ qua bước 3 thì app vẫn chạy, nhưng chỉ tìm theo từ khóa. Chỉ mục vector tự dựng ở luồng nền trong lần chạy đầu.

Chỉ mục GraphRAG (`output/`) không nằm trong repo. Không có nó, app trả lời từ các văn bản tìm được.

## Chạy ứng dụng

```powershell
.\.venv\Scripts\python.exe -X utf8 bk_agent.py
```

Lần đầu, mở trang **Cài đặt model** trong app để thêm mô hình và khóa API. Khóa được lưu mã hóa trên máy. Mô hình trên
đám mây có thể tính phí theo nhà cung cấp.

Đóng cửa sổ thì app thu xuống khay hệ thống. Muốn tắt hẳn, chọn **Thoát hẳn** ở khay.

Tạo lối tắt trên Desktop và Start Menu:

```powershell
.\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts
```

<details>
<summary>Chỉ chạy server, không mở cửa sổ (dành cho phát triển)</summary>

Mở hai cửa sổ PowerShell và đặt **cùng một** giá trị `MCP_APP_KEY`, vì agent đọc dữ liệu qua server MCP:

```powershell
# Cửa sổ 1
$env:MCP_APP_KEY = "<chuỗi ngẫu nhiên>"
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --port 8000

# Cửa sổ 2
$env:MCP_APP_KEY = "<chuỗi ngẫu nhiên>"
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server
```

Giao diện ở <http://127.0.0.1:8000>, tài liệu API ở <http://127.0.0.1:8000/docs>. Hai cổng 8000 và 8001 là cố định.

</details>

## Cấu hình

App chạy được với cấu hình mặc định. Muốn thay đổi, chép `.env.example` thành `.env` rồi sửa; ý nghĩa từng biến ghi ngay
trong [.env.example](.env.example). **Không commit `.env`.**

| Biến hay dùng | Mặc định | Ý nghĩa |
|---|---|---|
| `AGENT_MAX_STEPS` | 8 | Số bước tối đa mỗi lượt |
| `AGENT_MAX_SECONDS` | 120 | Thời gian tối đa mỗi lượt |
| `AGENT_MAX_TOKENS` | 180000 | Token tối đa cho các bước suy luận |
| `GRAPHRAG_GLOBAL_ENABLED` | true | Cho phép câu tổng quan dùng GraphRAG global |
| `STUDENT_MAIL_SEND_ENABLED` | false | Cho phép gửi email sau khi bạn xác nhận |
| `LANGFUSE_ENABLED` | false | Ghi trace; chỉ bật khi Langfuse đang chạy |

Thiết lập riêng: [Google Calendar](docs/google_calendar.md) · [Gửi email](docs/student_mail.md) ·
[Mô hình](docs/model_settings.md) · [PostgreSQL](docs/postgresql_chat.md) · [Langfuse](docs/tracing.md)

## An toàn và dữ liệu

- **Duyệt từng lần:** lưu lịch, đăng ký hoặc hủy lớp, gửi email và ghi lên Google đều cần bạn bấm đồng ý. Không có lựa
  chọn "luôn cho phép".
- **Agent bị giới hạn quyền:** không có công cụ gửi email hay chạy lệnh shell.
- **Mật khẩu:** bạn tự đăng nhập cổng đào tạo trong Chrome. Đừng gửi mật khẩu vào chat.
- **Dữ liệu nằm trên máy**, server chỉ nghe ở `127.0.0.1`. Khi dùng mô hình đám mây, nội dung cần để trả lời được gửi tới
  nhà cung cấp bạn chọn.
- **Agent ngoài:** quyền gọi công cụ bật tắt theo từng nhóm ở trang MCP. Hãy kiểm tra trang này trước khi dùng.

## Cấu trúc thư mục

```
bk_agent.py, desktop/   Cửa sổ và khay hệ thống
app/core/               Chat, vòng agent, bản nháp và xác nhận, mô hình, trí nhớ
app/skill_runtime/      Mã của từng skill
skills/                 Mô tả 14 skill (SKILL.md)
mcp_servers/            Server MCP: 37 công cụ, 7 nhóm
web/                    Giao diện React + Vite
input/                  Kho văn bản quy chế đã cắt đoạn (sinh tự động, không sửa tay)
config/, prompts/       Cấu hình và prompt
scripts/                Dựng kho văn bản, đánh chỉ mục, đánh giá
tests/, evals/          Kiểm thử và bộ câu hỏi đánh giá
docs/                   Tài liệu
```

## Kiểm thử và đánh giá

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests mcp_servers
cd web; npm test
```

Kết quả chính trong báo cáo đồ án (Chương 4):

| Phép đo | Kết quả |
|---|---|
| Truy hồi cơ bản, 182 câu có nhãn | hit@6 0,857 (BM25: 0,819; p = 0,17) |
| Trả lời đúng đủ, 89 câu có đáp án | 75,3% với truy hồi cơ bản |
| Từ chối đúng, 9 câu không có đáp án | 9/9 |
| Thời gian trả lời với truy hồi cơ bản, P50 / P95 | 6,0 / 13,6 giây |
| Chọn đúng kỹ năng, 400 tin nhắn mới | 98,0% (chuỗi định tuyến cũ: 82,8%; p < 0,001) |
| Tác vụ nhiều bước, 24 nhiệm vụ × 3 lần | 71/72 lần đạt |
| Ghi dữ liệu khi chưa được duyệt | 0 trong 72 lần chạy |

Bộ 400 tin nhắn do mô hình ngôn ngữ soạn, không phải của sinh viên thật; bộ tác vụ nhiều bước cũng đã dùng để sửa lỗi. Vì vậy hai kết quả này có thể lạc quan. Cách đo: [evals/agent/README.md](evals/agent/README.md).

> **Chú ý chi phí.** Các lệnh sau gọi API trả phí: `graphrag index`, `scripts/index_entities.py` (trừ `--dry-run`),
> `scripts/repair_index.py --execute`, `scripts/embed_existing_index.py --execute`, và mọi `scripts/eval_*` có
> `--with-model`.

## Hạn chế

- Truy hồi trên câu hỏi mơ hồ còn khó (hit@6 khoảng 0,79–0,83).
- Bộ câu hỏi đánh giá còn nhỏ, một phần đã dùng khi cải tiến hệ thống, và **chưa có đánh giá với người dùng thật**.
- Điểm chấm tay chỉ do một người, là tác giả, thực hiện.
- Agent chọn kỹ năng đúng nhiều hơn chuỗi định tuyến cũ trên bộ 400 tin nhắn, nhưng các tin nhắn này do mô hình ngôn ngữ soạn; chưa kiểm chứng trên tin nhắn của sinh viên thật.
- Chỉ chạy trên Windows, cho một người dùng. Chức năng đọc cổng đào tạo có thể hỏng khi cổng đổi giao diện.

## Hướng phát triển

- Thử cộng trọng số điểm BM25 và E5 thay cho RRF, thêm bước re-ranking.
- Kiểm tra tự động từng khẳng định với đoạn được trích dẫn.
- Mở rộng bộ câu hỏi, có ít nhất hai người chấm độc lập và thử nghiệm với người dùng.
- Giảm chi phí agent bằng danh mục công cụ hai tầng, đóng gói bộ cài đặt.

## Lỗi thường gặp

| Hiện tượng | Cách xử lý |
|---|---|
| Mọi trang báo lỗi 503 | Chưa build giao diện: chạy lại bước 2 ở phần Cài đặt |
| Báo cổng 8000 đang bị dùng | Tắt chương trình chiếm cổng, hoặc chọn "Thoát hẳn" ở khay nếu app còn chạy |
| Agent báo server MCP chưa chạy | Mở lại app. Nếu chạy tay, kiểm tra `MCP_APP_KEY` ở hai cửa sổ có giống nhau không |
| Mô hình Ollama hết thời gian chờ | Dùng mô hình nhỏ hơn, tăng thời gian chờ ở **Cài đặt model**, hoặc dùng mô hình đám mây |
| `logs/app.log` đầy lỗi "Failed to export spans" | Langfuse đang bật nhưng không chạy: đặt `LANGFUSE_ENABLED=false` |

## Đọc tiếp

- [Tài liệu học hệ thống từ đầu](docs/huong_dan/00_muc_luc.md) và [bản tóm tắt cho người mới](docs/huong_dan_nguoi_moi.md)
- [Vòng agent](docs/agent_runtime.md) · [System prompt](docs/system_prompt.md) · [Bộ nhớ](docs/memory.md)
- [Các chế độ tìm kiếm](docs/search_modes_plan.md) · [Kho văn bản](docs/input_guide.md) · [Sửa chỉ mục](docs/index_repair.md)
- [Danh sách skill](skills/README.md) · [Server MCP](mcp_servers/README.md)
- [Việc còn lại](docs/remaining_work.md) · [Nhật ký phát triển](docs/bk_agent_progress.md)

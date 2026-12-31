# BK-Agent

**Xây dựng tác tử hỗ trợ đa tác vụ cho sinh viên**, đồ án tốt nghiệp ngành Khoa học máy tính, Đại học Bách khoa Hà Nội.
Sinh viên thực hiện: Đinh Văn Thượng. Giảng viên hướng dẫn: TS. Trần Việt Trung.

BK-Agent là trợ lý cá nhân chạy trên máy tính Windows của sinh viên. Bạn hỏi bằng tiếng Việt, app tra quy chế kèm nguồn và
giúp làm các việc học vụ: xem thời khóa biểu và điểm, xếp lịch, soạn đơn, tìm đường trong trường. App làm việc như một
tác tử (agent): model AI tự chọn công cụ cần dùng, còn việc có hậu quả thì dừng lại chờ bạn duyệt.

> BK-Agent là sản phẩm cá nhân, **không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội**. Câu trả lời của AI có thể
> sai; với việc quan trọng, hãy đối chiếu với văn bản gốc.

## Mục lục

[Làm được gì](#làm-được-gì) · [Cài bản phát hành](#cài-bản-phát-hành) · [Chạy từ mã nguồn](#chạy-từ-mã-nguồn) ·
[An toàn và dữ liệu](#an-toàn-và-dữ-liệu) · [Kiến trúc](#kiến-trúc) · [Cấu trúc thư mục](#cấu-trúc-thư-mục) ·
[Kiểm thử và chi phí](#kiểm-thử-và-chi-phí) · [Hạn chế](#hạn-chế) · [Đọc tiếp](#đọc-tiếp)

## Làm được gì

| Bạn nhắn | BK-Agent làm |
|---|---|
| "Điều kiện xét tốt nghiệp là gì?" | Tra quy chế, trả lời kèm nguồn |
| "GPA kỳ vừa rồi của mình là bao nhiêu?" | Đọc cổng đào tạo trong cửa sổ trình duyệt bạn tự đăng nhập |
| "Tìm 3 buổi tối trống tuần sau để ôn thi" | Đọc lịch, tính giờ trống, lập bản nháp chờ duyệt |
| "Xếp giúp mình các lớp này không trùng giờ" | Đưa ra các phương án thời khóa biểu |
| "Soạn đơn xin bảo lưu" | Mở mẫu đơn để bạn điền và xem trước |
| "Chỉ đường tới D9" | Chỉ đường đi bộ trong khu Bách khoa |

- **Quy chế:** trả lời từ kho văn bản đi kèm, có trích dẫn; không tìm được căn cứ thì từ chối thay vì đoán. App kiểm tra văn
  bản mới của Trường và chỉ thêm vào kho khi bạn bấm.
- **Lịch cá nhân:** đọc, tìm giờ trống, thêm, sửa, xóa, lập kế hoạch ôn thi, xuất tệp `.ics`. Lời nhắc do Google Calendar gửi.
- **Học tập:** thời khóa biểu, GPA, CPA, điểm từng môn, xếp lớp, lập bản nháp đăng ký hoặc hủy lớp.
- **Đơn từ và email:** chọn mẫu đơn, xem trước; gửi qua Gmail của bạn là tùy chọn, mặc định tắt.
- **Tài liệu:** đọc ảnh và tệp đính kèm, hỏi đáp trên tài liệu của từng dự án học tập.
- **Tệp trên máy:** khi bạn bật công tắc, app tìm và đọc tài liệu trên máy, sửa trên một bản riêng để xem rồi tải về.
- **Mở rộng:** cài thêm skill (ZIP hoặc `SKILL.md`), thêm MCP server của bạn, hoặc cho agent khác dùng một phần công cụ.

## Cài bản phát hành

Dành cho người chỉ muốn dùng app. Phiên bản mô tả ở đây: **0.1.4**.

Cần Windows 10 hoặc 11 bản 64-bit và khoảng 1 GB trống. Không cần quyền quản trị, không cần cài Python hay Node.js.

1. Vào [trang phát hành của repo BK_agent](https://github.com/DinhThuong-Tee/BK_agent/releases/latest), tải
   `BK-Agent-Setup-<phiên bản>.exe`.
2. Mở bộ cài. Bộ cài chưa có chữ ký số nên Windows hiện «Windows protected your PC»: bấm **More info**, rồi **Run anyway**.
   Máy bật Smart App Control có thể chặn hẳn.
3. Lần mở đầu, app dẫn bạn chọn model AI (dùng key của mình hoặc model chạy trên máy), tải mô hình tìm kiếm quy chế và nối
   Google Calendar (tùy chọn).

Đóng cửa sổ thì app thu xuống khay hệ thống; muốn tắt hẳn, chọn **Thoát hẳn**. App tự tải và cài bản mới; tắt ở
**Cài đặt → Ứng dụng**. Trang này cũng có sao lưu dữ liệu và kiểm tra máy. Bản đóng gói không kèm GraphRAG.

## Chạy từ mã nguồn

Dành cho người phát triển. Cần Windows, Python 3.13, Node.js 20 và npm, và một model AI (API kiểu OpenAI hoặc Ollama). Chức
năng đọc cổng đào tạo cần Chrome hoặc Edge. Tesseract là tùy chọn, để đọc chữ trong ảnh ngay trên máy.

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

# 3. Mô hình embedding E5, khoảng 470 MB (nên cài; thiếu thì chỉ tìm bằng BM25)
.\.venv\Scripts\hf.exe download intfloat/multilingual-e5-small `
  onnx/model.onnx onnx/tokenizer.json onnx/config.json onnx/special_tokens_map.json onnx/tokenizer_config.json `
  --revision 614241f622f53c4eeff9890bdc4f31cfecc418b3 `
  --local-dir .cache\embeddings\models\multilingual-e5-small\614241f622f53c4eeff9890bdc4f31cfecc418b3

# 4. Mở app
.\.venv\Scripts\python.exe -X utf8 bk_agent.py
```

Lần đầu, thêm model ở trang **Cài đặt model**. Lối tắt trên Desktop và Start Menu:
`.\.venv\Scripts\python.exe -X utf8 -m desktop.shortcuts`.

Chạy từ repo dùng cổng cố định **8000** (app) và **8001** (MCP server); cổng bận thì tắt chương trình đang chiếm. Cấu hình
tùy chọn: chép `.env.example` thành `.env` rồi sửa, ý nghĩa từng biến ghi ngay trong [.env.example](.env.example).
**Không commit `.env`.** Chỉ mục GraphRAG (`output/`) không nằm trong repo; không có nó, app trả lời từ các đoạn văn bản tìm
được.

<details>
<summary>Chỉ chạy server, không mở cửa sổ</summary>

Mở hai cửa sổ PowerShell và đặt **cùng một** giá trị `MCP_APP_KEY`, vì agent đọc dữ liệu qua MCP server:

```powershell
# Cửa sổ 1
$env:MCP_APP_KEY = "<chuỗi ngẫu nhiên>"
.\.venv\Scripts\python.exe -X utf8 -m uvicorn app.main:app --port 8000

# Cửa sổ 2
$env:MCP_APP_KEY = "<chuỗi ngẫu nhiên>"
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server
```

Giao diện ở <http://127.0.0.1:8000>, tài liệu API ở <http://127.0.0.1:8000/docs>. Chạy kiểu này app không chặn trình duyệt
hay chương trình khác, nên chỉ dùng khi phát triển.

</details>

## An toàn và dữ liệu

**Duyệt trước khi làm**

- Sửa lịch, đăng ký hoặc hủy lớp, ghi lên Google, và đổi tên, chuyển, xóa tệp đều hiện bản xem trước và chờ bạn đồng ý từng
  lần. Không có lựa chọn "luôn cho phép".
- Gửi email đi đường riêng: chuẩn bị, rồi **Xác nhận gửi**. Agent không có công cụ gửi email hay chạy lệnh shell.
- Tệp gốc trên máy không bao giờ bị sửa nội dung; app chỉ tạo bản sửa để bạn tải về. Công tắc xem tệp mặc định tắt.
- Script của skill bạn cài thêm chỉ chạy trong sandbox WebAssembly không có mạng, và hỏi trước mỗi lần chạy.

**Dữ liệu đi đâu**

- Lịch sử chat, lịch, hồ sơ học tập và key nằm trên máy bạn; key model được mã hóa bằng Windows (DPAPI).
- Khi dùng model trên đám mây, câu hỏi và phần dữ liệu cần để trả lời (kể cả chữ đọc từ tệp) được gửi tới dịch vụ bạn chọn.
  App che một số thông tin cá nhân trước khi gửi, nhưng việc che theo mẫu có thể sót.
- Lịch Google không được gửi cho Gemini, DeepSeek và OpenRouter trừ khi bạn cho phép trong **Cài đặt model**.
- Bạn tự đăng nhập cổng đào tạo trong cửa sổ trình duyệt. Đừng gửi mật khẩu vào chat.
- App chỉ nghe ở `127.0.0.1`. Khi mở bằng cửa sổ desktop, trình duyệt và chương trình khác bị chặn khỏi giao diện và API
  dữ liệu. Cách chặn này không chống được phần mềm chạy bằng chính tài khoản Windows của bạn mà đọc bộ nhớ hay tệp của app.
- Agent bên ngoài chỉ gọi được công cụ của nhóm bạn đã bật ở trang MCP (mặc định tắt, riêng `ping` luôn gọi được). Chúng
  không bao giờ nhận dữ liệu của bạn: công cụ đọc dữ liệu hay tài khoản của bạn bị từ chối kể cả khi nhóm đã bật.

## Kiến trúc

```mermaid
flowchart LR
    W[Cửa sổ pywebview<br/>giao diện React] --> A[App FastAPI]
    A --> G[Vòng agent<br/>model chọn công cụ]
    G --> M[MCP server<br/>tiến trình riêng]
    G -->|việc có hậu quả| D[Bản nháp] --> C{Bạn duyệt?}
    C -->|Cho phép một lần| E[Kiểm tra lại,<br/>thực hiện, lưu biên nhận]
```

- **Vòng agent** tự viết, không dùng agent framework, có trần số bước, thời gian và token mỗi lượt. Một số tin nhắn (chào
  hỏi, `/hoi`, chat trong dự án) được xử lý thẳng, không qua vòng này.
- **MCP server** `mcp_servers` có 42 công cụ trong 8 server con; 15 skill có sẵn được mô tả ở `skills/`.
- **Tra cứu quy chế:** kết hợp BM25, đồ thị thực thể và vector E5 cục bộ, gộp bằng RRF. Bộ định tuyến theo từ khóa chọn một
  trong bốn chế độ:

| Chế độ | Cách tìm | Dùng cho |
|---|---|---|
| `linear` (mặc định) | Truy hồi văn bản như trên | Tra một thông tin cụ thể |
| `hybrid` | `linear` thêm GraphRAG local search | Câu cần liên kết nhiều ý |
| `local` | GraphRAG tìm quanh một đối tượng, rồi tìm đoạn văn bản cho từng ý | Câu về mối quan hệ |
| `global` | GraphRAG tổng hợp, rồi tìm đoạn văn bản cho từng ý | Câu tổng quan |

Ở mọi chế độ, không có đoạn văn bản làm nguồn thì không trả lời. Ba chế độ dùng GraphRAG cần chỉ mục `output/`. Chi tiết:
[kiến trúc đang chạy](docs/current_architecture.md).

## Cấu trúc thư mục

```
bk_agent.py, desktop/   Cửa sổ, khay hệ thống, lối tắt
app/core/               Chat, vòng agent, xác nhận, model, trí nhớ, cập nhật
app/skill_runtime/      Mã của từng skill
skills/                 Mô tả skill (SKILL.md) và registry
mcp_servers/            MCP server và công cụ
web/                    Giao diện React + Vite + TypeScript
input/                  Kho văn bản quy chế đã cắt đoạn (sinh tự động, không sửa tay)
config/, prompts/       Cấu hình và prompt
scripts/                Dựng kho văn bản, đánh chỉ mục, đánh giá, đóng gói (release/)
tests/, evals/          Kiểm thử và bộ câu hỏi đánh giá
docs/                   Tài liệu
```

## Kiểm thử và chi phí

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests mcp_servers
.\.venv\Scripts\python.exe -X utf8 scripts/lint_skills.py    # SKILL.md khớp với công cụ của MCP server
cd web; npm test
```

> **Lệnh tốn phí.** Các lệnh sau gọi API LLM hoặc embedding trả tiền, đừng chạy khi chưa được chủ dự án cho phép:
> `graphrag index`, `scripts/index_entities.py` (trừ `--dry-run`), `scripts/repair_index.py --execute`,
> `scripts/embed_existing_index.py --execute`, và mọi `scripts/eval_*` có `--with-model`.

Ngoài ra, chat bằng model trả phí cũng tính tiền theo nhà cung cấp. Cách đo và bộ câu hỏi: [evals/agent/README.md](evals/agent/README.md).

## Hạn chế

- Chỉ chạy trên Windows, cho một người dùng trên một máy.
- Truy hồi còn khó với câu hỏi mơ hồ. Bộ đánh giá còn nhỏ, một phần đã dùng khi cải tiến, và chưa có đánh giá với người dùng thật.
- Đọc cổng đào tạo có thể hỏng khi cổng đổi giao diện. Chữ đọc từ ảnh có thể sai dấu.

## Đọc tiếp

- Người mới: [bản tóm tắt](docs/huong_dan_nguoi_moi.md) và [tài liệu học hệ thống từ đầu](docs/huong_dan/00_muc_luc.md)
- Agent: [vòng agent](docs/agent_runtime.md) · [system prompt](docs/system_prompt.md) · [bộ nhớ](docs/memory.md) ·
  [guardrails](docs/guardrails.md)
- Skill và công cụ: [danh sách skill](skills/README.md) · [MCP server](mcp_servers/README.md) · [tab MCP](docs/mcp_servers.md) ·
  [skill người dùng](docs/local_skills.md)
- Thiết lập: [model](docs/model_settings.md) · [Google Calendar](docs/google_calendar.md) · [gửi email](docs/student_mail.md) ·
  [tệp trên máy](docs/computer_files.md) · [PostgreSQL](docs/postgresql_chat.md) · [Langfuse](docs/tracing.md)
- Dữ liệu và phát hành: [kho văn bản](docs/input_guide.md) · [giữ và sao lưu dữ liệu](docs/data_retention.md) ·
  [dựng và phát hành](docs/release.md)
- Tiến độ: [việc còn lại](docs/remaining_work.md) · [nhật ký phát triển](docs/bk_agent_progress.md)

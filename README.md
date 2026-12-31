# BK-Agent

Trợ lý cá nhân cho sinh viên Đại học Bách khoa Hà Nội, chạy trên máy tính Windows. Bạn hỏi bằng tiếng Việt: app tra quy chế
kèm nguồn và giúp làm các việc học vụ. Việc nào làm thay đổi dữ liệu của bạn thì app hỏi trước.

Đồ án tốt nghiệp ngành Khoa học máy tính. Sinh viên: Đinh Văn Thượng. Giảng viên hướng dẫn: TS. Trần Việt Trung.

> Đây **không phải sản phẩm chính thức của Trường**. AI có thể trả lời sai; việc quan trọng thì đối chiếu với văn bản gốc.

## Làm được gì

| Bạn nhắn | BK-Agent làm |
|---|---|
| "Điều kiện xét tốt nghiệp là gì?" | Tra quy chế, trả lời kèm nguồn |
| "GPA kỳ vừa rồi của mình là bao nhiêu?" | Đọc cổng đào tạo, trong cửa sổ trình duyệt bạn tự đăng nhập |
| "Tìm 3 buổi tối trống tuần sau để ôn thi" | Xem lịch, tìm giờ trống, lập kế hoạch chờ bạn duyệt |
| "Xếp giúp mình các lớp này không trùng giờ" | Đưa ra vài phương án thời khóa biểu |
| "Soạn đơn xin bảo lưu" | Mở mẫu đơn để bạn điền và xem trước |
| "Chỉ đường tới D9" | Chỉ đường đi bộ trong khu Bách khoa |

Ngoài ra app đọc được ảnh và tệp đính kèm, tìm tài liệu trên máy (khi bạn bật), và cài thêm được skill hoặc MCP server.

## Cài đặt

Cần Windows 10 hoặc 11 (64-bit) và khoảng 1 GB trống. Không cần quyền quản trị. Phiên bản hiện tại: **0.1.4**.

1. Tải `BK-Agent-Setup-<phiên bản>.exe` ở [trang phát hành](https://github.com/DinhThuong-Tee/BK_agent/releases/latest).
2. Mở bộ cài. Windows hiện «Windows protected your PC» vì bộ cài chưa có chữ ký số: bấm **More info**, rồi **Run anyway**.
3. Mở app và làm theo hướng dẫn lần đầu: chọn model AI (API key của bạn hoặc model chạy trên máy), tải mô hình tìm kiếm, nối
   Google Calendar (không bắt buộc).

Đóng cửa sổ thì app vẫn chạy ở khay hệ thống; muốn tắt hẳn, chọn **Thoát hẳn**.

## An toàn

- Sửa lịch, đăng ký hoặc hủy lớp, gửi email, đổi tên hay xóa tệp đều phải được bạn đồng ý từng lần.
- Nội dung tệp gốc trên máy không bị sửa; app chỉ tạo bản sửa để bạn tải về.
- Dữ liệu lưu trên máy bạn. Nếu dùng model trên đám mây, câu hỏi và phần dữ liệu cần để trả lời sẽ được gửi tới dịch vụ đó.
- Đừng gửi mật khẩu vào chat.

## Chạy từ mã nguồn

Cần Python 3.13, Node.js 20 và một model AI. Trong PowerShell, tại thư mục gốc của repo:

```powershell
py -3.13 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-embedding.txt
cd web; npm install; npm run build; cd ..
.\.venv\Scripts\python.exe -X utf8 bk_agent.py
```

Lần đầu, thêm model ở trang **Cài đặt model**. App dùng cổng 8000 và 8001. Cấu hình thêm: chép `.env.example` thành `.env`
(không commit tệp này).

Nên tải thêm mô hình tìm kiếm E5 (khoảng 470 MB); thiếu nó app chỉ tìm theo từ khóa:

```powershell
$rev = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
.\.venv\Scripts\hf.exe download intfloat/multilingual-e5-small `
  onnx/model.onnx onnx/tokenizer.json onnx/config.json onnx/special_tokens_map.json onnx/tokenizer_config.json `
  --revision $rev --local-dir .cache\embeddings\models\multilingual-e5-small\$rev
```

Chạy test:

```powershell
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider tests mcp_servers
cd web; npm test
```

> **Lệnh tốn phí** (gọi API trả tiền, chỉ chạy khi chủ dự án cho phép): `graphrag index`, `scripts/index_entities.py` (trừ
> `--dry-run`), `scripts/repair_index.py --execute`, `scripts/embed_existing_index.py --execute`, `scripts/eval_*` với
> `--with-model`.

## Cấu tạo

App FastAPI, giao diện React trong cửa sổ pywebview, vòng agent tự viết (không dùng framework) và một MCP server riêng chứa
công cụ. Tra cứu quy chế kết hợp BM25, đồ thị thực thể và vector E5; có thể dùng thêm Microsoft GraphRAG khi có chỉ mục.

## Hạn chế

Chỉ chạy trên Windows, một người dùng. Câu hỏi mơ hồ còn dễ tra sai. Chưa có đánh giá với người dùng thật.

## Đọc tiếp

- [Hướng dẫn cho người mới](docs/huong_dan_nguoi_moi.md) · [tài liệu học hệ thống từ đầu](docs/huong_dan/00_muc_luc.md)
- [Kiến trúc đang chạy](docs/current_architecture.md) · [vòng agent](docs/agent_runtime.md) · [guardrails](docs/guardrails.md)
- [Skill](skills/README.md) · [MCP server](mcp_servers/README.md)
- [Cài đặt model](docs/model_settings.md) · [Google Calendar](docs/google_calendar.md) · [gửi email](docs/student_mail.md) ·
  [tệp trên máy](docs/computer_files.md)
- [Phát hành](docs/release.md) · [việc còn lại](docs/remaining_work.md) · [nhật ký phát triển](docs/bk_agent_progress.md)

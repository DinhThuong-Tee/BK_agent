# Kiến trúc BK-Copilot đang chạy

Tài liệu này mô tả mã hiện tại sau bước F4. Các đề xuất dài hạn nằm ở
[bản thiết kế](student_ai_agent_architecture.md); chúng chưa phải tính năng đã triển khai.

## Thành phần

| Phần | Hiện trạng |
|---|---|
| Giao diện và API | FastAPI tại `app/main.py`, giao diện React + Vite + TypeScript trong `web/` (build vào `app/web/dist`). Danh sách route: `tests/golden/routes.txt`. |
| Chat và tác vụ | `app/core/chat/api.py` giữ thứ tự ưu tiên của các nhánh; `app/core/tasks/task_agent.py` xử lý tác vụ và xác nhận. `request_id` dùng fingerprint và receipt để phát lại an toàn. |
| Tra cứu quy chế | Mode luôn là `auto`. Phần truy xuất văn bản là BM25 cộng vector E5 cục bộ (ONNX, gộp RRF, `EMBEDDING_HYBRID_ENABLED` mặc định bật); khi vector chưa sẵn sàng, hoặc bản đóng gói chưa tải E5, thì dùng BM25. `QuestionRouter` chọn theo từ khóa bốn chế độ: `linear`, `hybrid` (linear + GraphRAG local), `local`, `global` (GraphRAG dẫn đường). Ở cả bốn chế độ, câu trả lời cần ít nhất một đoạn có nguồn: không có thì từ chối (404) và không gọi GraphRAG, bản tổng hợp chỉ bổ sung. Ở `local`/`global`, mỗi ý của bản tổng hợp được tìm thêm đoạn văn bản (tối đa 6 đoạn ngoài các đoạn của câu hỏi), model trả lời chỉ viết từ các đoạn đó; GraphRAG lỗi thì quay về `linear`. Trích dẫn là đúng các đoạn đã đưa cho model. |
| Dữ liệu | Chat hỗ trợ SQLite và PostgreSQL; lịch, skill và đồ thị cá nhân còn các kho riêng. Chưa hợp nhất schema, nhưng bốn kho SQLite cùng một cơ chế migration đánh số ([db_schema.md](db_schema.md)). Mọi đường dẫn đi từ ba gốc ở `app/core/paths.py`: `PROGRAM` (code), `HOME` (`data/`, `logs/`, `user_skills/`, `user_mcp/`, model E5) và `CORPUS` (quy chế, lịch năm học, chỉ mục); chạy từ repo thì cả ba là gốc repo. |
| Bản đóng gói | Nhận ra nhờ `release.json` cạnh code. Dữ liệu ở `%LOCALAPPDATA%\BK-Agent`, tự chọn cổng (`app/core/address.py`), lần đầu mở `/welcome` để chọn model, tải E5 và nối Google ([model_settings.md](model_settings.md)). Cách dựng và phát hành: [release.md](release.md). |
| Mã phiên | Khi vỏ desktop mở app, `app/core/entry.py` chỉ cho vào cửa sổ của app, tab trình duyệt mở bằng «Mở trên web» (`/enter/<mã>`, dùng một lần trong 2 phút, đổi lấy cookie của lần chạy đó) và server MCP do app mở (header `X-BK-Agent-Server`). Địa chỉ để ngỏ liệt kê ở `entry.OPEN`; route mới mặc định bị đóng (`tests/core/test_entry.py`). App mở lại thì tab cũ phải vào lại từ cửa sổ. Chạy bằng uvicorn thì không đòi mã. |
| Tự cập nhật (chỉ bản đóng gói) | `app/core/updates/`: mỗi ngày đọc một lần `latest.json` ký bằng Ed25519 (`feed.py`), tải nền bản mới và quy chế mới (`service.py`, tải tiếp được nhờ `app/core/download.py`). Bản mới được cài khi bấm nút hoặc khi «Thoát hẳn»; quy chế mới dùng từ lần mở app sau (`regulations.py`). `bk_agent.py` đếm số lần mở không thành công (`opening.py`): hỏng hai lần liền thì mời quay lại bản trước, bộ cài của nó còn trong `updates/`. |
| Sao lưu (chỉ bản đóng gói) | `app/core/backup.py`: một tệp ZIP chứa dữ liệu của sinh viên, không có key và đăng nhập. App tự giữ 3 bản trong `backups/`; khôi phục và xóa hết được làm ở lần mở app sau, trước khi mở tệp nào ([data_retention.md](data_retention.md)). Trang «Ứng dụng» (`/settings/app`, API ở `app/core/app_page.py`) có nút cho cả hai phần. |
| Kiểm tra máy | `app/core/checkup.py` (`/v1/checkup`, thẻ trên trang «Ứng dụng»): model, server công cụ, E5, kho quy chế, Google, ổ đĩa, địa chỉ; không gọi model. Server MCP tự tắt thì việc nền `server_link.keep_open` mở lại, tối đa 3 lần trong 10 phút, sau đó chờ nút «Mở lại». `app/core/diagnostics.py` gom gói chẩn đoán: kết quả kiểm tra và cuối nhật ký, đã che key, tên, mail, số dài; sinh viên đọc trước rồi tự gửi. App server không khởi động được thì cửa sổ hiện `desktop/trouble.py`: «Thử lại», «Quay lại bản …», «Lưu gói chẩn đoán». |
| Thư mục làm việc | Sinh viên chọn một thư mục bằng hộp thoại Windows; agent đọc trong đó và đề xuất sửa, tạo, xóa tệp chữ bằng server con `files`. App chỉ ghi sau «Cho phép một lần» trên thẻ hiện đủ thay đổi, và hoàn tác được ([work_folder.md](work_folder.md)). |
| Skill do ứng dụng sở hữu | Mỗi skill khai báo trong `skills/<skill>/skill.py` (route keyword, action của TaskAgent, hook) và được gom ở `skills/registry.py`. Lớp manifest tin cậy và `handler.py` đã gỡ ở commit 35f5be5. |
| Skill người dùng | ZIP khai báo được kiểm tra khi upload và không được chạy mã Python/JavaScript. ID built-in và registry tin cậy được dành riêng. |
| Định tuyến | Không còn cờ `SKILL_ROUTER_ENABLED`. Route keyword của các skill chạy trước TaskAgent; `app/core/tasks/gate.py` cho câu hỏi thuần đi thẳng tới hỏi đáp mà không gọi model intent. |

## Luồng tin nhắn hiện tại

```mermaid
flowchart TD
    U[Người dùng] --> API[POST /v1/chat]
    API --> R[Kiểm tra request_id và fingerprint]
    R -->|receipt cũ hợp lệ| REPLAY[Phát lại phản hồi đã lưu]
    R -->|yêu cầu mới| ORDER[Kiểm tra ưu tiên trong chat_api]
    ORDER --> FIXED[/hoi, chào hỏi]
    ORDER --> PROJECT[Hỏi đáp dự án]
    ORDER --> AGENT[Vòng agent: model chọn tool]
    AGENT --> READ[Tool đọc và câu trả lời]
    AGENT --> DRAFT[Bản nháp qua TaskAgent]
    FIXED & PROJECT & READ & DRAFT --> SAVE[Lưu state và receipt]
    SAVE --> RESPONSE[Trả phản hồi]
```

Mỗi skill tự khai báo tool, action và route từ khóa (chỉ để gợi ý) trong `app/skill_runtime/<skill>/skill.py`; không còn shadow router,
handler tin cậy hay cờ `*_ENABLED`. Thứ tự ưu tiên, vị trí claim và lưu receipt thuộc `app/core/chat/api.py`.

## Luồng xác nhận

```mermaid
flowchart LR
    ASK[Yêu cầu có tác dụng phụ] --> DRAFT[Tạo bản nháp / xem trước]
    DRAFT --> PENDING[Chờ người dùng chốt]
    PENDING -->|chốt| VALIDATE[Kiểm tra lại trạng thái]
    VALIDATE --> EXECUTE[Thực hiện bằng đường cũ]
    EXECUTE --> RECEIPT[Lưu kết quả / receipt]
    PENDING -->|hủy hoặc chưa rõ| HOLD[Không thực hiện]
```

Sơ đồ diễn tả ranh giới chat hiện có, không khẳng định mọi API phụ đều đã đi qua
approval gate. API `/v1/planner/*` cũ (không có xác nhận) đã được gỡ ngày 2026-11-16.

## Link trong câu trả lời

Câu trả lời do model viết chỉ được có link bấm được tới địa chỉ có trong nguồn đã dùng để viết nó
(review F026, lộ trình Q12). Một link lạ (chép từ tệp đính kèm, từ một trang bị cài link, hoặc model tự
bịa) vẫn hiện nguyên địa chỉ nhưng chỉ là chữ, không phải thẻ `<a>`.

- Server gửi danh sách `links` trong `ChatResponse` (`app/core/links.py: source_links`):
  - hỏi đáp quy chế: địa chỉ trong các đoạn nguồn đưa cho model cộng `url` của trích dẫn
    (`service.answer_links`); bản tổng hợp GraphRAG và tệp đính kèm không được tính;
  - hỏi đáp dự án: địa chỉ trong các đoạn tài liệu của dự án;
  - bản xem trước và danh sách có chữ do model viết hoặc lấy từ dịch vụ khác (tiêu đề, ghi chú lịch, tiêu đề
    sự kiện Google, ghi chú bảng lớp, thông báo của cổng QLĐT): `[]`;
  - skill người dùng: địa chỉ trong hướng dẫn và ngữ cảnh của skill;
  - câu hỏi lại do model viết (`ask_user` của agent): `[]`.
- `links = null`: phản hồi do app tự soạn (trả lời tác vụ, danh sách mẫu đơn lấy từ bảng thủ tục đã kiểm),
  mọi link vẫn bấm được. Đường nào mới cho model viết chữ trả lời phải tự đặt `links`.
- Trình duyệt (`web/src/chat/Markdown.tsx: linkPolicy`) so địa chỉ sau khi chuẩn hóa: scheme và host chữ
  thường, bỏ `#…`, bỏ `/` cuối. Lịch sử lưu trước khi có `links` mà có trích dẫn: chỉ `url` của trích dẫn bấm
  được. Phần đang stream: chưa có link ngoài nào bấm được.
- Link trang của app (`[Kết nối](/connections)`) luôn bấm được, mở trong cùng tab; `//host`, `/\host` và
  `/v1/…` (API) không thành link. Link `mailto:` của thẻ soạn đơn nằm trong thẻ, không qua Markdown.

## Ranh giới đang giữ

`app/` còn các façade để bảo toàn import và điểm monkeypatch cũ. Kiểm thử kiến trúc
(`tests/structure/test_architecture_imports.py`) còn **2 ngoại lệ import**: `skill_bridge → registry` (có chủ ý) và
`custom_skills.skills → registry`. Skill người dùng nằm ở `user_skills/`. Xem [cách thêm skill](local_skills.md) và
[việc còn lại](remaining_work.md).

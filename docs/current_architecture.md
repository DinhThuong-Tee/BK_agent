# Kiến trúc BK-Agent đang chạy

Tài liệu này mô tả code hiện tại, đối chiếu lần cuối ngày 2026-12-31 (mã của bản 0.1.4 và sau đó). Các đề xuất dài hạn nằm ở
[bản thiết kế](student_ai_agent_architecture.md); phần nào chưa làm thì ghi ở [việc còn lại](remaining_work.md).

## Thành phần

| Phần | Hiện trạng |
|---|---|
| Vỏ desktop | `bk_agent.py` và `desktop/`: cửa sổ pywebview, khay hệ thống, chỉ một bản chạy, thông báo Windows; mở đăng nhập Google/mail trong trình duyệt hệ thống. |
| Giao diện và API | FastAPI tại `app/main.py`, giao diện React + Vite + TypeScript trong `web/` (build vào `app/web/dist`). Danh sách route: `tests/golden/routes.txt`. |
| Chat và tác vụ | `app/core/chat/api.py` giữ thứ tự ưu tiên của các nhánh; `app/core/chat/main_path.py` đưa tin nhắn vào vòng agent (`app/core/agent/runtime.py`: model chọn tool, có trần bước, giây và token); `app/core/tasks/task_agent.py` giữ bản nháp, xác nhận và receipt. `request_id` dùng fingerprint và receipt để phát lại an toàn. |
| Server công cụ | `mcp_servers/`: tiến trình riêng (cổng 8001 khi chạy từ repo), 42 tool trong 8 server con (`mcp_servers/servers.yaml`), agent thấy tên `mcp__<server con>__<tool>`. Tool đọc thuần chạy ở server này; tool nháp và tool cần dữ liệu của lượt chạy trong tiến trình app (`app/core/agent/mcp_tools.py`, [mcp_server_plan.md](mcp_server_plan.md)). |
| Tra cứu quy chế | Mode luôn là `auto`. Phần truy xuất văn bản là BM25 cộng vector E5 cục bộ (ONNX, gộp RRF, luôn bật: `embedding_hybrid_enabled` trong `app/core/settings.py`, không có biến môi trường để tắt); khi vector chưa sẵn sàng, hoặc bản đóng gói chưa tải E5, thì dùng BM25. `QuestionRouter` chọn theo từ khóa bốn chế độ: `linear` (mặc định, cả khi chưa rõ dạng câu hỏi; chỉ câu so sánh, quan hệ hay tổng quan mới gọi GraphRAG, 2026-12-30), `hybrid` (linear + GraphRAG local), `local`, `global` (GraphRAG dẫn đường). Ở cả bốn chế độ, câu trả lời cần ít nhất một đoạn có nguồn: không có thì từ chối (404) và không gọi GraphRAG, bản tổng hợp chỉ bổ sung. Ở `local`/`global`, mỗi ý của bản tổng hợp được tìm thêm đoạn văn bản (tối đa 6 đoạn ngoài các đoạn của câu hỏi), model trả lời chỉ viết từ các đoạn đó; GraphRAG lỗi hoặc tắt thì quay về `linear`. Bản đóng gói không kèm GraphRAG. Trích dẫn là đúng các đoạn đã đưa cho model. |
| Văn bản mới | Cài đặt → «Văn bản mới» (`/settings/school`, API `/v1/school-updates`, `app/skill_runtime/student_qa/school_updates/`): sinh viên tự thêm văn bản của Trường từ API sổ tay CTSV, RSS của `hust.edu.vn` hoặc địa chỉ `*.hust.edu.vn`, đọc cả tệp đính kèm. Lưu ở `HOME/data/user_corpus`, tách khỏi kho chính; chỉ tìm bằng BM25 và đoạn nào cũng ghi là chưa đối chiếu. Không có tool agent nào thêm văn bản ([school_updates_plan.md](school_updates_plan.md)). |
| Dữ liệu | Chat và dự án học tập dùng SQLite, hoặc PostgreSQL khi đặt `CHAT_DATABASE_URL`; lịch, skill và đồ thị cá nhân mỗi thứ một tệp SQLite. Chưa hợp nhất schema, nhưng bốn kho SQLite cùng một cơ chế migration đánh số ([db_schema.md](db_schema.md)). Mọi đường dẫn đi từ ba gốc ở `app/core/paths.py`: `PROGRAM` (code), `HOME` (`data/`, `logs/`, `user_skills/`, `user_mcp/`, model E5) và `CORPUS` (quy chế, lịch năm học, chỉ mục); chạy từ repo thì cả ba là gốc repo. |
| Bản đóng gói | Nhận ra nhờ `release.json` cạnh code. Dữ liệu ở `%LOCALAPPDATA%\BK-Agent`, tự chọn cổng (`app/core/address.py`), lần đầu mở `/welcome` để chọn model, tải E5 và nối Google ([model_settings.md](model_settings.md)). Cách dựng và phát hành: [release.md](release.md). |
| Mã phiên | Khi vỏ desktop mở app, `app/core/entry.py` chỉ cho vào cửa sổ của app (`/enter/<mã>` đổi lấy cookie của lần chạy đó) và server MCP do app mở (header `X-BK-Agent-Server`). Địa chỉ để ngỏ liệt kê ở `entry.OPEN`; route mới mặc định bị đóng (`tests/core/test_entry.py`). Trình duyệt không vào được: `http://bk-agent.localhost` chỉ hiện trang bảo mở cửa sổ app. Chạy bằng uvicorn thì không đòi mã. |
| Tự cập nhật (chỉ bản đóng gói) | (Chạy từ repo: `app/core/source_copy.py` chỉ hiện phiên bản và so với bản đã phát hành khi bấm nút.) `app/core/updates/`: mỗi ngày đọc một lần `latest.json` ký bằng Ed25519 (`feed.py`), tải nền bản mới và quy chế mới (`service.py`, tải tiếp được nhờ `app/core/download.py`). Bản mới được cài khi bấm nút, khi «Thoát hẳn», hoặc khi app đã ở khay 10 phút mà không có việc dở (`desktop/quiet_update.py`, `app/core/idle.py`); quy chế mới dùng từ lần mở app sau (`regulations.py`). `bk_agent.py` đếm số lần mở không thành công (`opening.py`): hỏng hai lần liền thì mời quay lại bản trước, bộ cài của nó còn trong `updates/`. |
| Sao lưu (chỉ bản đóng gói) | `app/core/backup.py`: một tệp ZIP chứa dữ liệu của sinh viên, không có key và đăng nhập. App tự giữ 3 bản trong `backups/`; khôi phục và xóa hết được làm ở lần mở app sau, trước khi mở tệp nào ([data_retention.md](data_retention.md)). Trang «Ứng dụng» (`/settings/app`, API ở `app/core/app_page.py`) có nút cho cả hai phần. |
| Kiểm tra máy | `app/core/checkup.py` (`/v1/checkup`, thẻ trên trang «Ứng dụng»): model, server công cụ, E5, kho quy chế, Google, ổ đĩa, địa chỉ; không gọi model. Server MCP tự tắt thì việc nền `server_link.keep_open` mở lại, tối đa 3 lần trong 10 phút, sau đó chờ nút «Mở lại». `app/core/diagnostics.py` gom gói chẩn đoán: kết quả kiểm tra và cuối nhật ký, đã che key, tên, mail, số dài; sinh viên đọc trước rồi tự gửi. App server không khởi động được thì cửa sổ hiện `desktop/trouble.py`: «Thử lại», «Quay lại bản …», «Lưu gói chẩn đoán». |
| Tệp trên máy | Sinh viên bật một công tắc; agent tìm và đọc tệp trên mọi ổ đĩa bằng server con `files`, làm bản sửa riêng để xem trong app rồi tải về. Tệp gốc không bao giờ bị sửa; đổi tên, chuyển, xóa cần «Cho phép một lần» và hoàn tác được ([computer_files.md](computer_files.md)). |
| Skill có sẵn | 15 skill. Mỗi skill có `skills/<skill>/SKILL.md` (mô tả, cách làm, tài liệu tham khảo) và `app/skill_runtime/<skill>/skill.py` (khai báo tool, action, route từ khóa, hook), gom ở `skills/registry.py`. |
| Skill người dùng | Gói ZIP được kiểm tra khi tải lên, nằm ở `user_skills/`. Mã trong `tools/` không bao giờ chạy; script khai báo trong `scripts/` chỉ chạy trong sandbox WebAssembly không có mạng, sau «Cho phép một lần» cho từng lần chạy ([user_skill_script_sandbox.md](user_skill_script_sandbox.md)). ID của skill có sẵn được dành riêng. |
| Định tuyến | Model của vòng agent tự chọn skill và tool. Route từ khóa của các skill và `app/core/tasks/gate.py` chỉ tạo gợi ý `suggested_skill` (`app/core/chat/route_hint.py`), không gọi model và không trả lời thay. |
| Lọc an toàn | `app/core/guardrails.py`: từ chối tin nhắn xin nội dung gây hại, đánh dấu chỉ dẫn lạ trong kết quả tool và tệp, che bí mật trong câu trả lời ([guardrails.md](guardrails.md)). `app/core/pii.py` che dữ liệu cá nhân trước khi gửi model. |

## Luồng tin nhắn hiện tại

```mermaid
flowchart TD
    U[Người dùng] --> API[POST /v1/chat hoặc /v1/chat/stream]
    API -->|trả lời thẻ hỏi lại| AGENT
    API --> SAFE{Mật khẩu hoặc nội dung gây hại?}
    SAFE -->|có| REFUSE[Từ chối, không gọi model]
    SAFE -->|không| ORDER[Xét theo thứ tự trong chat/api.py]
    ORDER -->|1| CMD["/hoi: trả lời quy chế có nguồn"]
    ORDER -->|2| PROJECT[Chat trong dự án]
    ORDER -->|3| HELLO[Chào hỏi, cảm ơn]
    ORDER -->|4| BARE[Thiếu session_id hoặc request_id: chỉ hỏi quy chế]
    ORDER -->|5| AGENT[Vòng agent: model chọn tool]
    AGENT --> READ[Tool đọc, rồi câu trả lời]
    AGENT --> ASK[Thẻ hỏi lại]
    AGENT --> DRAFT[Bản nháp qua TaskAgent, chờ duyệt]
    CMD & PROJECT & HELLO & READ & ASK & DRAFT --> SAVE[Lưu tin nhắn và receipt]
```

Mỗi nhánh có lưu đều giữ receipt của `request_id` trước khi chạy: gửi lại cùng `request_id` và cùng nội dung thì phát lại
phản hồi đã lưu, khác nội dung thì trả 409. Nhánh thiếu `session_id` hoặc `request_id` không lưu gì. Thứ tự ưu tiên thuộc
`app/core/chat/api.py`; chi tiết từng bước ở `app/core/CLAUDE.md`.

## Luồng xác nhận

```mermaid
flowchart LR
    ASK[Yêu cầu có tác dụng phụ] --> DRAFT[Tạo bản nháp / xem trước]
    DRAFT --> PENDING[Chờ người dùng chốt]
    PENDING -->|«Cho phép một lần» hoặc «chốt»| VALIDATE[Kiểm tra lại trạng thái]
    VALIDATE --> EXECUTE[Thực hiện]
    EXECUTE --> RECEIPT[Lưu kết quả / receipt]
    PENDING -->|hủy hoặc chưa rõ| HOLD[Không thực hiện]
```

Sơ đồ diễn tả ranh giới của chat, không khẳng định mọi API phụ đều đi qua bước duyệt. Gửi mail có đường riêng, không phải
tool của agent: chuẩn bị → «Xác nhận gửi» → gửi (`mail_send.py`), mặc định tắt (`STUDENT_MAIL_SEND_ENABLED`). Bộ nhớ của
agent chỉ ghi trên máy nên không có thẻ duyệt ([memory.md](memory.md)).

## Link trong câu trả lời

Câu trả lời do model viết chỉ được có link bấm được tới địa chỉ có trong nguồn đã dùng để viết nó
(review F026, lộ trình Q12). Một link lạ (chép từ tệp đính kèm, từ một trang bị cài link, hoặc model tự
bịa) vẫn hiện nguyên địa chỉ nhưng chỉ là chữ, không phải thẻ `<a>`.

- Server gửi danh sách `links` trong `ChatResponse` (`app/core/links.py: source_links`):
  - hỏi đáp quy chế: địa chỉ trong các đoạn nguồn đưa cho model cộng `url` của trích dẫn
    (`service.answer_links`); bản tổng hợp GraphRAG và tệp đính kèm không được tính;
  - câu trả lời của vòng agent: địa chỉ trong kết quả các tool đã đọc (`app/core/agent/answer.py`);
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

`app/chat_store.py` và `app/chat_postgres.py` là hai điểm patch của test, chuyển tiếp tới `app/db/repositories/`. Kiểm thử
kiến trúc (`tests/structure/test_architecture_imports.py`) còn **2 ngoại lệ import**:
`app.core.skills.bridge → skills.registry` (có chủ ý) và `app.skill_runtime.custom_skills.skills → skills.registry`.
Xem [cách thêm skill](local_skills.md) và [việc còn lại](remaining_work.md).

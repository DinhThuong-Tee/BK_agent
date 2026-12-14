# BK-Copilot — Giai đoạn 1: Khảo sát hiện trạng

> **Bản khảo sát tại thời điểm trước tái cấu trúc, giữ làm tài liệu lịch sử.**
> Một số đường dẫn và mô tả bên dưới đã thay đổi qua các bước A–F4. Xem
> [kiến trúc đang chạy](../current_architecture.md) để biết trạng thái mới nhất,
> [bảng việc còn lại](../remaining_work.md) cho các phần chưa triển khai. Không dùng
> bản khảo sát này để suy ra rằng mọi đề xuất ở giai đoạn 2 đã hoàn thành.

**Phạm vi:** đọc mã nguồn, cấu hình, tài liệu và cấu trúc dữ liệu hiện có để làm cơ sở cho đề xuất tái cấu trúc. Tài liệu này mô tả runtime hiện tại; chưa sửa mã và không thay thế các dữ liệu đang có.

## Tóm tắt

BK-Copilot hiện là ứng dụng trợ lý sinh viên local, một người dùng, dùng FastAPI và giao diện HTML/CSS/JavaScript thuần. Ứng dụng đã có RAG tài liệu, quản lý hội thoại, tác vụ lịch, tích hợp Telegram/Google Calendar, adapter Playwright cho cổng HUST, không gian dự án và hệ Skills mở rộng.

Điểm nghẽn chính không phải thiếu chức năng đơn lẻ mà là ranh giới kiến trúc chưa thống nhất:

1. Điều phối HTTP và thứ tự chọn chức năng còn tập trung trong `app/main.py`.
2. `app/chat_tasks.py` chứa state machine lớn cho lịch, đăng ký, đồ thị cá nhân, xác nhận và phục hồi tác vụ.
3. Skills tích hợp sẵn, skill ZIP tư vấn và các tool Python tin cậy là ba cơ chế khác nhau; skill ZIP không có quyền gọi tool.
4. Hội thoại có thể dùng SQLite hoặc PostgreSQL, trong khi lịch, đồ thị cá nhân, trạng thái skill và Telegram vẫn có kho riêng. Schema hiện được tạo/điều chỉnh khi chạy, chưa có Alembic.
5. Giao diện trò chuyện có các thẻ thao tác nhưng còn là JavaScript thuần; các trang dự án, kết nối và Skills vẫn là màn hình riêng.
6. Tích hợp đăng ký HUST có code adapter nhưng chưa được kiểm chứng thật: `config/hust_adapter.json` đặt `audited: false`.

## Hiện trạng runtime

### Kiến trúc và luồng tin nhắn

`run_local.py` chạy Uvicorn ở `127.0.0.1:8000`. `app/main.py` khởi tạo FastAPI, gắn router và phục vụ giao diện. API `/v1/chat` nhận schema Pydantic từ [app/schemas.py](../../app/schemas.py). Chat web tạo `session_id` và `request_id`; nội dung, payload câu trả lời và một phần state được lưu server-side. `request_id` có fingerprint để từ chối dùng lại cùng ID cho nội dung khác.

Với chat thường, `main.chat()` xử lý theo thứ tự:

1. Nếu có `project_id`, bind session vào dự án và gọi `project_advisor.answer()`; không chạy router tác vụ toàn cục.
2. Lệnh `/skill` gọi skill mở rộng tư vấn theo ID.
3. Một số cụm từ quản lý dự án, Skills hoặc kết nối mở thẻ thao tác trong chat qua bộ nhận diện rule-based.
4. Yêu cầu soạn đơn/email được nhận diện bằng từ khóa và trả về form action.
5. `TaskAgent` xác định yêu cầu tác vụ; intent có thể đi qua parser cục bộ hoặc model theo cấu hình và được kiểm tra bằng schema.
6. Nếu TaskAgent không xử lý, semantic skill router có thể chọn skill tư vấn đã bật; nếu không có match rõ ràng, câu hỏi đi vào RAG.

Luồng này giúp giữ các bảo vệ sẵn có nhưng việc phân luồng chưa được gom vào một orchestrator có state/schema chung. Chat trong dự án là nhánh riêng; quản lý form, skill và task cũng có bộ router riêng.

### Thành phần hiện có

| Vùng | Thành phần / nguồn chính | Trách nhiệm và giới hạn |
|---|---|---|
| API/web | [app/main.py](../../app/main.py), [app/chat_routes.py](../../app/chat_routes.py) | Gắn router, điều phối `POST /v1/chat`, session, attachment và ảnh chụp trình duyệt HUST. `main.py` còn giữ nhiều nhánh nghiệp vụ. |
| Câu trả lời tri thức | [app/service.py](../../app/service.py), [app/retrieval.py](../../app/retrieval.py), [app/routing.py](../../app/routing.py) | LinearRAG-style BM25 + mở rộng thực thể; adapter chạy Microsoft GraphRAG CLI nếu index/CLI sẵn sàng. Model DeepSeek tổng hợp; fallback trả đoạn truy xuất. |
| Tác vụ | [app/chat_tasks.py](../../app/chat_tasks.py), [app/task_intents.py](../../app/task_intents.py), [app/agent_runtime.py](../../app/agent_runtime.py) | Typed intent, state machine, xác nhận, tiếp tục, nhiều tác vụ. `chat_tasks.py` hiện là module lớn, 56 KB. |
| Tool/task adapters | [app/agent_tools.py](../../app/agent_tools.py), [app/copilot_tools.py](../../app/copilot_tools.py), [app/hust_browser.py](../../app/hust_browser.py) | Hàm truy cập đồ thị, Google và Playwright. Selector HUST phải đến từ cấu hình được kiểm chứng, không lấy từ LLM. |
| Skill mở rộng | [app/skills.py](../../app/skills.py), [app/skill_router.py](../../app/skill_router.py), [skill/](../../skill/) | ZIP validation, metadata routing, nạp hướng dẫn/tài liệu theo yêu cầu, tạo câu trả lời advisory. Manifest hiện chỉ chấp nhận `capabilities: [advisory]`; `tools` và `data_scopes` bị giới hạn rỗng. |
| Built-in skills | [app/builtin_skills.py](../../app/builtin_skills.py) | Danh mục skill tin cậy được code đăng ký: QA, calendar, đăng ký, forms, profile, workflows, projects, connectors, custom-skill manager, document reader. Một số routing là rule-based; action TaskAgent được map tới skill ID. |
| Đơn/email | [app/student_requests.py](../../app/student_requests.py) | Bốn mẫu: hỏi đăng ký học tập, học phí/công nợ, bảo lưu/trở lại, phúc tra điểm. Email tạo bằng bản nháp; app không tự gửi qua SMTP/API. Đơn phúc tra tải dạng `.txt`, phải kiểm tra mẫu chính thức. |
| Dự án | [app/projects.py](../../app/projects.py), [app/project_advisor.py](../../app/project_advisor.py), [app/project_documents.py](../../app/project_documents.py) | Tạo/sửa metadata, trích xuất PDF/DOCX/PPTX/text, tìm đoạn theo token và trả lời scoped theo dự án. Không dùng GraphRAG chung cho tài liệu dự án. |
| Lịch/nhắc | [app/planner.py](../../app/planner.py), [app/telegram_calendar.py](../../app/telegram_calendar.py), [app/google_calendar.py](../../app/google_calendar.py), [app/private_graph.py](../../app/private_graph.py) | API planner cũ, calendar/chat actions, Telegram worker, OAuth Google và đồ thị lịch/tín chỉ tồn tại song song. |
| Web client | [app/web/index.html](../../app/web/index.html), [app/web/chat.js](../../app/web/chat.js), [app/web/styles.css](../../app/web/styles.css) | Chat client JavaScript thuần. `chat.js` còn phụ trách hiển thị form, thẻ quản lý, auth, citations, uploads và trạng thái. Trang `/planner` và `/requests` chuyển về `/`; `/projects`, `/connections`, `/skills` vẫn được phục vụ. |
| Cấu hình | [app/settings.py](../../app/settings.py), [.env.example](../../.env.example), [requirements.txt](../../requirements.txt) | DeepSeek advisory, model intent riêng, OCR/Vision, Telegram. Một số biến/provider khác nhau giữa intent, advisory và vision. |

### API và trang chính

- `POST /v1/chat`; `/v1/chat/sessions`, `/messages`, `/attachments`, `/hust/inspect`, `/hust/screenshot`.
- `/v1/planner/*`: import/preview/OCR, CRUD event, `.ics`, API cũ vẫn còn dù `/planner` redirect.
- `/v1/google/*`: trạng thái, OAuth callback, disconnect, sync.
- `/v1/telegram/*`: trạng thái, ghép, test, disconnect và nền gửi nhắc.
- `/v1/student-requests/*`: danh sách template và tạo draft.
- `/v1/projects/*`: CRUD metadata, đọc/tải/xóa tài liệu.
- `/v1/skills`: upload ZIP, list, bật/tắt, xóa; built-in catalog được trả riêng.
- `/health`: trạng thái ứng dụng, số passage tuyến tính và trạng thái sẵn sàng GraphRAG.

## Dữ liệu và rủi ro migration

| Kho hiện tại | Nội dung / cách ghi hiện tại | Rủi ro nếu chuyển |
|---|---|---|
| [data/chat.sqlite3](../../data/chat.sqlite3), hoặc PostgreSQL khi `CHAT_DATABASE_URL` có giá trị | Session state JSON, pending action, receipts, messages, temporary extracted attachments và trạng thái thử HUST. PostgreSQL tables hiện tự `CREATE TABLE IF NOT EXISTS`; không có versioned migration. | Cần chuyển session UUID, JSON state, thứ tự messages, payload/citations, receipt idempotency và attachments TTL. Không bỏ state đang chờ hay làm request đã xử lý thành request mới. SQLite sang PostgreSQL hiện không tự chuyển. |
| [data/planner.sqlite3](../../data/planner.sqlite3) | Bảng `lessons`; schema có additive ALTER lúc mở DB. API cũ còn hoạt động. | Schema cũ có thể thiếu category/status; recurrence được bung thành từng hàng, cần giữ ID, timezone, conflict và trạng thái. |
| [data/telegram-calendar.sqlite3](../../data/telegram-calendar.sqlite3) | Events và delivery log có status, attempts, retry time, unknown. Worker dùng DB làm nguồn nhắc hiện tại. | Không được coi việc migrate event là đủ: notification status/unique occurrence/unknown phải được chuyển để tránh gửi lặp hoặc bỏ nhắc sau restart. |
| [data/private_graph.sqlite3](../../data/private_graph.sqlite3) | JSON nodes/edges cho học phần, tín chỉ, tiên quyết, lịch; nguồn có provenance như `user-confirmed`, `google-confirmed`. | Flatten vào memory facts có thể mất loại node, quan hệ, nguồn và semantics cho kiểm tra tiên quyết/xung đột. Chuyển phải giữ nodes/edges và nhãn nguồn. |
| [data/skills.sqlite3](../../data/skills.sqlite3), `skill/.skills.sqlite3`, [skill/](../../skill/) | Có DB cũ và DB hiện hành; code có logic chuyển metadata/instructions và skill folder. Built-ins nằm trong code. | Cần giữ ID/version/enabled state, tránh trùng built-in ID, không coi mã `tools/` đã tải là đã chạy. |
| Project tables | SQLite chat DB hoặc bảng Postgres tùy `CHAT_DATABASE_URL`; một phần schema được tạo từ `projects.connection()`. | Migrate cùng conversation/project relationship; tài liệu đã được trích xuất thành text, không phải original binary. Cần giữ thứ tự/chunk/page separators và ownership session. |
| [input/](../../input/) và [output/](../../output/) | 115 nguồn Markdown dùng runtime Linear retriever; GraphRAG parquet/index là artefact tái tạo được nhưng không tự ý bỏ. | Source registry, nguồn/citation, provenance và cấu hình index phải cùng phiên bản. Output index có thể rebuild, không thay thế bản backup trước cutover. |
| Google/Telegram token/recipient | Credential và recipient lưu ở các file riêng trong `data/`; Google token được bảo vệ theo nền tảng, Telegram token/recipient tách riêng. | Không đưa secrets vào conversation DB, logs, backup chia sẻ hoặc migration report. Migrate metadata/recipient có consent; secret chỉ dùng cơ chế bảo vệ thích hợp. |

Rủi ro xuyên suốt: ứng dụng hiện là single-user local, chưa có `user_id`/RBAC; các hành động gửi ra ngoài không thể rollback về mặt thế giới thực; Google/Telegram có thể trả kết quả không rõ; HUST selectors chưa audited. Workspace hiện không có metadata Git hoạt động (`git status` trả `not a git repository`), nên chưa thể đảm bảo yêu cầu commit riêng/rollback bằng Git nếu chưa thiết lập baseline version control.

## Tái sử dụng, thay thế, giữ lại

**Tái sử dụng:** corpus Markdown và source registry; `StudentAdvisoryService`/retrievers sau khi bọc bằng contract tool; schema Pydantic domain lịch/intents; policy xác nhận TaskAgent; Google OAuth, Telegram pairing/worker logic; project text extraction; ZIP validator; kiểm thử 18 module hiện có.

**Tách/viết lại theo ranh giới:** `main.chat()` thành router mỏng; `TaskAgent` lớn thành graph/state nodes; `chat.js` thành React components; schema `CREATE TABLE` rải rác thành repositories + Alembic; các store lịch thành một `ScheduleRepository`; built-in skill metadata/dispatch thống nhất với Skill runtime; upload skill có version/review/permission model.

**Chưa xóa ngay:** các API `/v1/planner/*`, SQLite cũ, GraphRAG index và custom skill folder. Chỉ retire sau parity tests, data reconciliation, rollback rehearsal và cửa sổ quan sát đạt yêu cầu.

**Chưa triển khai nhưng mục tiêu yêu cầu:** React/TypeScript, DeepAgents/LangGraph, MCP, Elasticsearch, Alembic, memory SQLite tách biệt, Langfuse/LangSmith, provider matching dataset, `GradesProvider`, e-mail sender và benchmark harness.

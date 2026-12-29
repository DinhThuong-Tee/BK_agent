# Lược đồ SQLite của BK-Agent

Tài liệu này liệt kê mọi bảng SQLite mà app tự tạo khi chạy, theo từng tệp. Mỗi kho có một module sở hữu, và
module đó tạo bảng ngay lần đầu mở kết nối. Không có công cụ migration chung cho SQLite. Từ 2026-12-16, riêng
kho lịch có migration đánh số (mục 2). Các kho còn lại vẫn chạy `CREATE … IF NOT EXISTS` mỗi lần mở, qua
`app/core/sqlite_db.py::open_db`.

Đường dẫn trong bảng tính từ `HOME` (`app/core/paths.py`): gốc repo khi chạy từ repo, `%LOCALAPPDATA%\BK-Agent` ở bản đóng gói.

| Tệp | Module sở hữu | Cách tạo / nâng lược đồ |
|---|---|---|
| `data/chat.sqlite3` | `app/db/repositories/chat_store.py` (patch qua `app/chat_store.py`), `app/db/repositories/project_store.py` | `CHAT_DDL` mỗi lần mở; `_upgrade_sqlite` một lần cho mỗi tệp trong mỗi tiến trình |
| `data/telegram-calendar.sqlite3` | `app/skill_runtime/personal_calendar/calendar_store.py` | migration đánh số `calendar_schema.py`, bảng `schema_version` |
| `user_skills/.skills.sqlite3` | `app/skill_runtime/custom_skills/skills.py` | `SKILLS_DDL` mỗi lần mở; chép một lần từ `data/skills.sqlite3` cũ |
| `data/private_graph.sqlite3` | `mcp_servers/services/study_profile/private_graph.py` | `GRAPH_DDL` mỗi lần mở, bật `PRAGMA foreign_keys`; nâng tệp cũ bằng `scripts/migrate_private_graph.py` |

Nếu đặt `CHAT_DATABASE_URL`, kho chat và dự án học tập chạy trên PostgreSQL. Phía PostgreSQL có migration riêng
(`app/db/migrations/0001…0004_*.sql`, `app/db/runner.py`, bảng `schema_migrations`); xem
[postgresql_chat.md](postgresql_chat.md). Nhánh này không đổi gì. `data/planner.sqlite3` là kho của API planner đã
gỡ: app không mở nó nữa, tệp được giữ nguyên ([local_planner.md](local_planner.md)).

## 1. Chat: `data/chat.sqlite3`

| Bảng | Cột | Ghi chú |
|---|---|---|
| `sessions` | `id` TEXT PK, `state` TEXT | trạng thái tác vụ của cuộc trò chuyện (JSON: `pending`, `history`, `listed`, …), kể cả bản nháp đang chờ duyệt |
| `receipts` | `session`, `request`, `fingerprint`, `response`, `created_at` REAL; PK(`session`, `request`) | request receipt chống chạy lại khi gửi trùng `request_id`; `fingerprint` là SHA-256 của yêu cầu (`request_fingerprint`). Bị xóa sau 30 ngày (`RECEIPT_TTL_SECONDS`). Chỉ mục `receipts_created_idx(created_at)` |
| `attachments` | `id` TEXT PK, `session`, `text`, `expires` REAL | chữ đã đọc từ tệp/ảnh đính kèm, có hạn |
| `hust_attempts` | `portal`, `semester`, `code`, `status`; PK(`portal`, `semester`, `code`) | còn lại từ BK-Copilot; hiện không code nào đọc hay ghi bảng này |
| `chat_messages` | `id` INTEGER PK AUTOINCREMENT, `session`, `request`, `role`, `text`, `payload`; UNIQUE(`session`, `request`, `role`) | mọi tin nhắn; `payload` là JSON card/kết quả |
| `chat_summaries` | `session` TEXT PK, `upto_id` INTEGER, `summary`, `updated_at` REAL | tóm tắt các lượt cũ tới `chat_messages.id = upto_id` ([memory.md](memory.md)) |
| `chat_search` | bảng ảo FTS5: `body`, `session` UNINDEXED, `message_id` UNINDEXED; `tokenize='unicode61'` | chỉ mục `session_search`, nội dung đã gập dấu (`routing_text.fold`) |

`_upgrade_sqlite` chạy một lần cho mỗi tệp trong mỗi tiến trình. Nó thêm cột `receipts.created_at` vào tệp tạo
trước khi có cột này và gán giờ nâng cấp cho receipt cũ, nên các receipt đó được giữ thêm 30 ngày. Nó cũng tạo chỉ
mục `receipts_created_idx`, và nếu `chat_search` còn trống thì đánh chỉ mục lại toàn bộ `chat_messages`.

Dự án học tập (`project_store.py`) dùng chung tệp này và bật `PRAGMA foreign_keys`:

| Bảng | Cột | Ghi chú |
|---|---|---|
| `study_projects` | `id` TEXT PK, `name`, `subject`, `level`, `student_goal`, `deadlines`, `custom_instructions`, `student_notes`, `created_at`, `updated_at` (TEXT, mặc định `CURRENT_TIMESTAMP`) | một dự án học tập |
| `study_documents` | `id` TEXT PK, `project_id` → `study_projects(id)` ON DELETE CASCADE, `filename`, `content`, `created_at` | tài liệu của dự án; chỉ mục `study_documents_project_idx(project_id)` |
| `study_sessions` | `session_id` TEXT PK, `project_id` → `study_projects(id)` ON DELETE CASCADE | cuộc trò chuyện gắn với dự án; chỉ mục `study_sessions_project_idx(project_id)` |

Bên PostgreSQL các bảng này có tên khác: `chat_sessions`, `chat_receipts`, `chat_attachments`, `chat_hust_attempts`,
`chat_messages`, cùng các bảng `study_*` (migration `0003_runtime_tables.sql`).

## 2. Lịch: `data/telegram-calendar.sqlite3`

| Bảng | Cột | Ghi chú |
|---|---|---|
| `events` | `id` TEXT PK, `data` TEXT | một lịch cá nhân, lưu nguyên JSON (giờ, lặp `recurrence`, `excluded_starts`, nhắc, etag Google, …) |
| `deliveries` | `event_id`, `occurrence` (ISO có múi giờ), `status`, `attempts` INTEGER mặc định 0, `retry_at` REAL mặc định 0; PK(`event_id`, `occurrence`) | Không còn dùng từ khi bỏ Telegram (2026-12-19); giữ lại vì migration không xóa dữ liệu cũ. Từng là sổ gửi nhắc Telegram cho từng lần diễn ra. `status` có thể là `sending`, `sent`, `failed` hoặc `unknown` |
| `chat_notices` | `event_id`, `occurrence`; PK cả hai | Không còn dùng từ khi bỏ Telegram (2026-12-19); giữ lại vì migration không xóa dữ liệu cũ. Từng ghi lời nhắc bị lỡ đã báo trong chat |
| `delivery_acknowledgements` | `event_id`, `occurrence`, `acknowledged_at` TEXT; PK(`event_id`, `occurrence`) | sinh viên đã xem một mục trong «kiểm tra nhắc lịch». Bảng **không** thuộc migration: bản cũ tạo nó ở lần xác nhận đầu tiên, nên có tệp không có bảng này. Không còn dùng |
| `schema_version` | `version` INTEGER PK, `name` TEXT, `applied_at` TEXT (ISO, UTC) | mỗi migration đã chạy một dòng |

### Migration của kho lịch

Code nằm ở `app/skill_runtime/personal_calendar/calendar_schema.py`:

- `MIGRATIONS` là danh sách `(số, tên, các câu lệnh)`. Migration 1 (`events_deliveries_chat_notices`) là lược đồ
  `CALENDAR_DDL` cũ, viết bằng `IF NOT EXISTS`.
- `calendar_store.connection()` gọi `migrate(conn)` ở lần mở đầu tiên của mỗi tệp trong mỗi tiến trình (gọi lại
  nếu tệp bị xóa).
- `migrate` mở `BEGIN IMMEDIATE` trước khi đọc phiên bản. Nhờ vậy, nếu một tiến trình thứ hai cũng mở tệp, nó phải
  chờ, rồi thấy không còn migration nào để chạy. Mọi migration chưa chạy được áp theo thứ tự số trong cùng một giao
  dịch, và ghi vào `schema_version`. Một câu lệnh lỗi làm hoàn tác cả giao dịch, nên tệp vẫn ở phiên bản cũ.
- Tệp tạo trước 2026-12-16 không có `schema_version` (phiên bản 0). Migration 1 nhận lại các bảng sẵn có mà không
  sửa dòng nào: lịch, sổ gửi, thông báo chat và receipt xác nhận cũ đều được giữ.
- Nếu tệp có phiên bản cao hơn code đang chạy biết (một app mới hơn đã mở nó), migration không đụng vào tệp.
- Thêm migration: nối `(số kế tiếp, tên, câu lệnh)` vào cuối danh sách. Không sửa hay đánh số lại migration đã phát
  hành, và mỗi câu lệnh phải chạy được trên tệp ở phiên bản ngay trước.

Test: `tests/personal_calendar/test_calendar_schema_migrations.py` chạy migration trên fixture tệp kiểu cũ
`tests/fixtures/calendar_store_v0.sql`.

## 3. Skill người dùng: `user_skills/.skills.sqlite3`

| Bảng | Cột | Ghi chú |
|---|---|---|
| `skills` | `id` TEXT PK, `version`, `name`, `description`, `instructions`, `enabled` INTEGER mặc định 1, `created_at` | dạng bản ghi cũ; dòng nào còn `instructions` thì được chuyển một lần thành thư mục `user_skills/<id>/` |
| `skill_versions` | `id`, `version`, `status` (`pending_review`, `published`, `archived`), `content_hash`, `storage_path`, `created_at`, `reviewed_at`; PK(`id`, `version`) | phiên bản gói ZIP đã tải lên ([local_skills.md](local_skills.md)) |

Khi `.skills.sqlite3` chưa có mà `data/skills.sqlite3` cũ còn, app chép tệp cũ sang một lần.

## 4. Graph hồ sơ học tập: `data/private_graph.sqlite3`

| Bảng | Cột | Ghi chú |
|---|---|---|
| `nodes` | `id` TEXT PK, `kind`, `label`, `data` (JSON), `source` | dữ kiện hồ sơ: môn, lớp, hạn, tài liệu, …; chỉ mục `idx_nodes_kind(kind)` |
| `edges` | `src` → `nodes(id)`, `relation`, `dst` → `nodes(id)` (ON DELETE CASCADE), `source`, `recorded_at` (ISO UTC), `effective_status` mặc định `active`; PK(`src`, `relation`, `dst`) | quan hệ giữa dữ kiện; chỉ mục `idx_edges_relation_dst`, `idx_edges_relation_src` |
| `node_history` | `version_id` INTEGER PK, `node_id`, `kind`, `label`, `data`, `source`, `superseded_at` | bản cũ của một nút trước khi bị ghi đè; chỉ mục `idx_node_history_node(node_id)` |

Chi tiết nằm ở [private_graph.md](private_graph.md). Tệp từ trước khi có `recorded_at`, `effective_status` hoặc
`node_history` được nâng bằng `scripts/migrate_private_graph.py`; app không tự nâng các tệp này.

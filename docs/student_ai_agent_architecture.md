# Kiến trúc BK Student Agent đa tác vụ

> **Tài liệu thiết kế đích.** Các bảng PostgreSQL toàn phần, Redis,
> Elasticsearch, React, HUST SSO và MCP bên dưới là phương án tương lai,
> không phải mô tả triển khai hiện tại. Xem
> [kiến trúc đang chạy](current_architecture.md) trước khi áp dụng tài liệu này.

## Đã triển khai và còn đề xuất

| Chủ đề | Hiện trạng | Hướng thiết kế |
|---|---|---|
| Giao diện | React + Vite + TypeScript trong `web/`, build vào `app/web/dist` | Thay giao diện HTML/JS cũ từ Giai đoạn 6 (2026-11). |
| Điều phối | Nhánh ưu tiên trong `chat_api.py`; router tất định mới chỉ đối chiếu shadow, cờ mặc định tắt | Dispatch theo registry sau khi có kiểm thử đối chiếu và phê duyệt riêng. |
| Skill | Năm manifest tại `skills/<skill>/`, handler tin cậy gọi lại mã cũ; cả hai cờ cho từng skill mặc định tắt | Mở rộng capability và chuyển nghiệp vụ theo từng bước. |
| Retrieval | BM25 mặc định; mã hybrid ONNX/RRF có nhưng cờ tắt | Chỉ bật khi đạt ngưỡng chất lượng và độ trễ đã duyệt. |
| Lưu trữ | Chat hỗ trợ SQLite/PostgreSQL, các kho lịch/skill/hồ sơ riêng | Mô hình lưu trữ thống nhất ở phần dưới chưa triển khai. |
| Tích hợp | Google Calendar, Telegram và adapter HUST hiện có | SSO/MCP và approval gate thống nhất vẫn là đề xuất. |

Hiện có **52 ngoại lệ import** trong test kiến trúc. Bước F3 giảm tiếp các
ngoại lệ và commit E dispatch thật đều đang hoãn; xem
[việc còn lại](remaining_work.md).

> Cập nhật phạm vi: sản phẩm hiện là ứng dụng tải về cho **một người dùng trên
> máy cá nhân**, không cần đăng nhập hay vai trò admin/student. Các phần SSO,
> `user_id`, RBAC và Redis bên dưới chỉ là phương án mở rộng khi triển khai
> nhiều người; không phải điều kiện để phát triển bản hiện tại. Skills local đầu
> tiên được mô tả tại [local_skills.md](./local_skills.md).

## Mục tiêu

Chuyển BK-Copilot từ chatbot tra cứu và tác vụ lịch thành một trợ lý cá nhân cho
sinh viên HUST. Hệ thống hỗ trợ nhiều tác vụ có giới hạn quyền rõ ràng, cho phép
thêm **skill dạng gói khai báo** và cá nhân hoá bằng bộ nhớ có thể kiểm soát.

Các nhóm tác vụ ưu tiên:

1. Hỏi đáp quy chế, học phần, thủ tục và hỗ trợ điền biểu mẫu ở dạng bản nháp.
2. Lịch học/công việc, nhắc việc và đồng bộ Google Calendar/Telegram sau khi
   người dùng xác nhận.
3. Ghép đề tài nghiên cứu với giảng viên, lab, bộ môn theo hồ sơ, sở thích và
   yêu cầu đề tài.
4. Cố vấn học tập: đọc điểm/trạng thái học tập **chỉ qua API hoặc SSO chính
   thức được cấp quyền**, rồi đưa khuyến nghị minh bạch.
5. Soạn email, đơn và tài liệu; chỉ gửi ra ngoài khi người dùng duyệt bản cuối.

Không tự động đăng ký học phần, gửi email, hoặc ghi dữ liệu ngoài hệ thống mà
không có bước xác nhận rõ ràng.

## Phân vai lưu trữ đề xuất (chưa triển khai)

| Thành phần | Vai trò | Không dùng cho |
|---|---|---|
| PostgreSQL | Nguồn dữ liệu chuẩn: tài khoản, consent, hội thoại, tác vụ, skill, facts đã xác nhận, nhật ký hành động | Semantic search độ trễ thấp trên toàn bộ corpus |
| Redis | Short-term memory: cửa sổ hội thoại, trạng thái LangGraph, khoá chống chạy trùng, rate limit và cache có TTL | Lưu hồ sơ/memory lâu dài |
| Elasticsearch | Chỉ mục có thể tái tạo: tài liệu HUST, chunks, embeddings, tóm tắt hội thoại và memory được phép truy hồi; hybrid BM25 + vector + filter theo user | Nguồn dữ liệu duy nhất hoặc state giao dịch |
| Object storage | Tệp upload, bản nháp đơn/tài liệu và gói skill; PostgreSQL chỉ lưu metadata/hash/ACL | Nhúng toàn bộ binary vào database |

Elasticsearch có thể hỗ trợ **long-term memory retrieval**, nhưng bản ghi gốc và
quyết định consent phải nằm ở PostgreSQL. Điều này giúp xoá đúng phạm vi khi sinh
viên yêu cầu “quên tôi”, kiểm toán được vì sao agent dùng một memory, và dựng lại
index an toàn.

## Kiến trúc đích

```mermaid
flowchart LR
  U[Sinh viên] --> FE[React web / chat]
  FE --> API[FastAPI API gateway]
  API --> ID[HUST SSO / identity]
  API --> SUP[LangGraph supervisor]
  SUP --> RAG[Knowledge & memory retrieval]
  SUP --> A1[Cố vấn học tập]
  SUP --> A2[Lịch & nhắc việc]
  SUP --> A3[Đề tài & giảng viên]
  SUP --> A4[Soạn đơn / email]
  SUP --> SR[Skill runner]
  RAG --> ES[(Elasticsearch)]
  SUP --> PG[(PostgreSQL)]
  SUP --> RD[(Redis)]
  SR --> MCP[MCP / approved connectors]
  A2 --> EXT[Google Calendar / Telegram]
  A4 --> EXT
  ID --> HUST[Hệ thống HUST chính thức]
  API --> OBJ[Object storage]
```

Supervisor chỉ chọn agent/skill trong allowlist theo `capability`, quyền đã cấp,
độ nhạy dữ liệu và trạng thái task. Mọi hành động có side effect đi qua một
`approval gate`: tạo bản nháp -> hiển thị diff/tóm tắt -> người dùng xác nhận ->
thực thi idempotent -> ghi audit log.

## Skill upload, tương tự Claude nhưng an toàn hơn

Skill không được là ZIP chứa Python/JavaScript chạy trực tiếp trên máy chủ. Phiên
bản đầu nên chỉ nhận **gói declarative**, được kiểm tra schema và duyệt trước khi
public:

```text
skill.zip
├── skill.yaml          # manifest bắt buộc
├── instructions.md     # hướng dẫn cho model
├── schemas/input.json  # input được validate
├── schemas/output.json # output được validate
└── assets/             # template DOCX/Markdown, không có executable
```

Ví dụ `skill.yaml`:

```yaml
id: hust-email-request
version: 1.0.0
name: Soạn email xin xác nhận
description: Tạo email nháp theo dữ liệu sinh viên cung cấp.
capabilities: [document_draft]
tools: []
data_scopes: [profile.basic, academic.course]
requires_confirmation: false
publisher: verified-hust
```

Quy trình: upload -> quét archive/hash/virus -> validate manifest/schema -> kiểm
tra prompt injection và cấm executable -> tạo phiên bản `pending_review` -> admin
duyệt -> `published`. Skill gọi hệ thống ngoài phải dùng connector/MCP đã đăng ký,
khai báo scopes, quota và `requires_confirmation: true`. Không cho skill tự lấy
token, đọc toàn bộ memory hay gọi URL tuỳ ý.

## Mô hình dữ liệu PostgreSQL

Các bảng cốt lõi:

| Nhóm | Bảng | Nội dung |
|---|---|---|
| Danh tính | `users`, `student_profiles`, `oauth_connections`, `consents` | định danh, ngành/khoá tuỳ chọn, token mã hoá, scope và thời hạn đồng ý |
| Hội thoại | `conversations`, `messages`, `attachments`, `agent_runs`, `tool_calls` | transcript chuẩn, tệp, trace và idempotency key |
| Bộ nhớ | `memory_items`, `memory_sources`, `memory_preferences`, `memory_deletion_jobs` | facts/sở thích/mục tiêu được xác nhận, provenance, TTL, trạng thái index |
| Skills | `skills`, `skill_versions`, `skill_installations`, `skill_reviews` | manifest, checksum, publisher, phiên bản và quyền cài theo user |
| Tác vụ | `tasks`, `approvals`, `outbox_events`, `audit_logs` | workflow, confirmation, event delivery, kiểm toán |

`memory_items` có các cột tối thiểu: `id`, `user_id`, `kind`, `content`,
`source_message_id`, `confidence`, `confirmed_at`, `expires_at`, `visibility`,
`index_status`, `created_at`, `updated_at`. Chỉ facts có consent và chưa hết hạn
mới được đẩy sang Elasticsearch.

Index Elasticsearch tách ít nhất ba loại tài liệu:

* `hust_knowledge_v1`: tài liệu công khai, có `source`, `effective_date`,
  `faculty`, `embedding`.
* `user_memory_v1`: filter bắt buộc `user_id`, có `memory_id`, `kind`, TTL,
  embedding; không chứa token, mật khẩu, điểm chi tiết nếu chưa cấp scope.
* `conversation_summary_v1`: tóm tắt có TTL và `conversation_id`; không index
  nguyên transcript mặc định.

## Luồng bộ nhớ và cá nhân hoá

1. Một tin nhắn đi vào PostgreSQL; Redis giữ 10–20 lượt gần nhất và state task.
2. Bộ phân loại dữ liệu nhận diện PII, điểm, thông tin sức khoẻ/tài chính và yêu
   cầu consent trước khi dùng ngoài phiên.
3. Memory extractor chỉ đề xuất facts. Người dùng xác nhận facts nhạy cảm; với
   sở thích vô hại, UI cho phép xem/sửa/xoá ngay.
4. Outbox worker index bản đã được phép sang Elasticsearch. Vì dùng outbox,
   không xảy ra tình trạng “đã báo lưu memory” nhưng index thất bại âm thầm.
5. Khi trả lời, retrieval luôn filter theo `user_id`, scope và TTL; prompt nhận
   provenance, không nhận toàn bộ lịch sử.
6. Xoá tài khoản hoặc rút consent tạo deletion job: xoá/ẩn dữ liệu PostgreSQL,
   xoá document Elasticsearch và object storage, sau đó lưu audit tối thiểu.

## Ánh xạ từ code hiện có

Hiện tại state chat và receipts nằm trong SQLite ở
[`app/chat_store.py`](../app/chat_store.py); planner, private graph và Telegram
cũng có SQLite riêng. Đây là phù hợp cho local prototype nhưng chưa có `user_id`,
RBAC, consent hay worker index nên chưa thể cá nhân hoá nhiều sinh viên an toàn.

`TaskAgent` ở [`app/core/tasks/task_agent.py`](../app/core/tasks/task_agent.py) và vòng lặp có giới
hạn ở [`app/core/agent/runtime.py`](../app/core/agent/runtime.py) là nền tốt để tách thành
LangGraph supervisor. Các integrations hiện hữu Google Calendar, Telegram và
cổng HUST phải trở thành tool có scope/approval, không được skill gọi trực tiếp.

API chat hiện tại ở [`app/main.py`](../app/main.py) chưa có xác thực người dùng;
đây là blocker số một trước khi đọc điểm, lưu profile hay cá nhân hoá giữa các
thiết bị. Retrieval hiện hữu ở [`app/skill_runtime/student_qa/service.py`](../app/skill_runtime/student_qa/service.py) và GraphRAG
có thể tiếp tục phục vụ knowledge chung trong khi Elasticsearch được đưa vào dần.

## Lộ trình triển khai

### Giai đoạn 1 — Multi-user foundation

* Thêm HUST SSO/OIDC hoặc tài khoản nội bộ có liên kết MSSV sau xác minh.
* Thay `chat_store` SQLite bằng PostgreSQL repository, thêm migration Alembic,
  `user_id` và `conversation_id` vào API.
* Đưa context ngắn hạn/task checkpoints sang Redis có TTL; vẫn lưu transcript và
  agent trace ở PostgreSQL.
* Bổ sung RBAC (`student`, `counselor`, `admin`) và consent screen.

Tiêu chí hoàn thành: hai tài khoản không đọc được hội thoại, history, file hay
calendar draft của nhau; mọi tool call có `actor_id` và correlation id.

### Giai đoạn 2 — Memory & retrieval

* Thêm memory proposal/confirmation UI, bảng `memory_items` và outbox worker.
* Tạo Elasticsearch hybrid retrieval: BM25 + dense vector + metadata filter.
* Hiển thị “agent dùng memory nào” và trang quản lý/xoá memory.

Tiêu chí hoàn thành: xoá một memory sẽ không còn được retrieval sau khi worker
xử lý; index có thể dựng lại từ PostgreSQL mà không mất nguồn gốc.

### Giai đoạn 3 — Skill platform

* Cài đặt manifest validator, virus/archive scan, publisher verification và
  versioned registry.
* Chạy skill declarative trong isolated worker; dùng signed connector catalog.
* Trang upload/review/install/uninstall/audit; quota theo user và skill.

Tiêu chí hoàn thành: gói có executable, path traversal, prompt chứa tool ngoài
allowlist hoặc yêu cầu scope chưa cấp bị từ chối.

### Giai đoạn 4 — Student workflows

* Research matching từ hồ sơ giảng viên/lab đã được xác minh, có giải thích tiêu
  chí match và link nguồn.
* Draft email/đơn bằng template theo đơn vị; gửi email chỉ sau preview/confirm.
* Lịch thông minh và nhắc việc qua các connector hiện có.
* Cố vấn học tập sau khi có API/SSO chính thức từ HUST; hiển thị dữ liệu nguồn và
  không đưa ra quyết định học vụ thay nhà trường.

## Rủi ro và nguyên tắc bắt buộc

* Điểm, lịch học, MSSV và dữ liệu cố vấn là dữ liệu nhạy cảm: mã hoá token, phân
  quyền theo scope, retention ngắn và audit bắt buộc.
* Không dùng browser automation để thu thập hàng loạt điểm hoặc bypass HUST SSO.
  Chỉ tích hợp khi có API/chủ trương được phép.
* Tài liệu quy chế phải có nguồn, ngày hiệu lực và cơ chế thay thế bản cũ.
* Prompt, file upload và kết quả connector là dữ liệu không tin cậy; không thể
  sửa system policy hoặc mở thêm tool.
* Cần rate limit, budget tool/model, retry idempotent và human approval cho mọi
  hành động bên ngoài.

## Quyết định cần chốt trước khi code

1. Nguồn xác thực: HUST SSO/OIDC chính thức, hay tài khoản nội bộ ở MVP?
2. Có API được uỷ quyền cho điểm/TKB không? Nếu chưa có, Giai đoạn 4 chỉ làm
   import do sinh viên cung cấp và ghi rõ nguồn.
3. Hạ tầng chạy: một server Docker Compose hay Kubernetes; dịch vụ managed hay
   self-hosted cho PostgreSQL/Redis/Elasticsearch?
4. Ai duyệt và phát hành skill: đội quản trị trung tâm, hay từng khoa/lab có
   publisher đã xác minh?

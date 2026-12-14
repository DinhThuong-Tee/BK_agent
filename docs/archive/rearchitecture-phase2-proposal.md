# BK-Copilot — Giai đoạn 2: Đề xuất kiến trúc skill-based

> **Đề xuất để tham khảo, chưa phải sơ đồ runtime.** Một phần khung A–F4 đã
> được triển khai nhưng các bước di trú dữ liệu, dispatch skill theo registry,
> PostgreSQL toàn phần, React, SSO và MCP trong tài liệu này chưa hoàn thành.
> Xem [kiến trúc đang chạy](../current_architecture.md) và
> [việc còn lại](../remaining_work.md). Bước F3 hiện hoãn, không tự thực hiện theo
> lộ trình cũ trong tài liệu này.

**Trạng thái:** đề xuất để duyệt; chưa triển khai code, chưa migrate dữ liệu, chưa xóa kho cũ.

## 1. Mục tiêu và nguyên tắc

Mục tiêu là thay chuỗi `if/else` trong router bằng một agent có bốn lớp tách bạch:

1. **Orchestrator:** DeepAgents/LangGraph nhận yêu cầu, dùng state/checkpointer, chọn skill theo ngữ nghĩa, hỏi bổ sung, gọi năng lực được cấp phép và tạm dừng để người dùng duyệt.
2. **Tools/capabilities:** hợp đồng có schema, giới hạn quyền, idempotency và kết quả có kiểu. Tool tra cứu quy chế là năng lực chung duy nhất được mở cho orchestrator theo yêu cầu hiện tại. Các thao tác riêng của skill chỉ được nạp sau khi skill đã được chọn.
3. **Skills:** thư mục `SKILL.md` + references/templates + metadata; hướng dẫn hội thoại và workflow. Tích hợp bên ngoài đi qua MCP client/server được allowlist, không cho model gọi URL hoặc shell tùy ý.
4. **Memory:** SQLite riêng để cá nhân hóa; tách khỏi lịch sử chat PostgreSQL. Facts có nguồn, trạng thái xác nhận và consent; academic graph giữ nguyên dạng quan hệ.

Mọi side effect đi qua chu trình: **draft → preview → user approval → validate lại → execute → audit/receipt**. Việc đọc quy chế không cần approval; gửi mail, lưu/xóa lịch, sync Google, đăng ký cổng trường và ghi memory đều phải tuân chính sách riêng.

DeepAgents hỗ trợ nạp Skills theo từng lớp và có cơ chế skill-gated tools: tool của skill chỉ khả dụng sau khi agent đọc skill; tài liệu hiện hành ghi yêu cầu `deepagents>=0.7.22` cho skill tools. Đây là lý do nên kiểm tra bằng một spike nhỏ trước khi khóa dependency hoặc xây lại orchestration rộng. [DeepAgents Skills](https://docs.langchain.com/oss/python/deepagents/skills)

## 2. Cấu trúc thư mục đích

Đề xuất giữ repo một dự án, gom backend/frontend theo trách nhiệm thay vì đổi tên toàn repo trong một lần:

```text
bk-copilot/
├── backend/
│   ├── app/
│   │   ├── main.py                    # tạo FastAPI, gắn routers, lifespan
│   │   ├── api/                       # chat, projects, skills, memory, integrations
│   │   ├── agent/
│   │   │   ├── graph.py               # DeepAgents/LangGraph entry
│   │   │   ├── state.py               # typed graph state
│   │   │   ├── routing.py             # skill/intent selection, deterministic guards
│   │   │   └── approvals.py            # create/resume/reject pending action
│   │   ├── tools/
│   │   │   └── regulations/           # search_regulations -> Linear + GraphRAG + citations
│   │   ├── capabilities/              # typed in-process adapters, not uploaded code
│   │   ├── skills_runtime/            # scan, version, publish, progressive loading
│   │   ├── skills/
│   │   │   ├── student-forms/SKILL.md
│   │   │   ├── advisor-matching/SKILL.md
│   │   │   ├── study-coach/SKILL.md
│   │   │   └── schedule-reminder/SKILL.md
│   │   ├── memory/                    # SQLite profile/preferences/facts/academic graph
│   │   ├── integrations/
│   │   │   ├── telegram/              # pairing, provider, worker, outbox
│   │   │   ├── google_calendar/       # OAuth + provider adapter
│   │   │   └── hust/                  # Playwright adapter, audited=false by default
│   │   ├── db/                        # SQLAlchemy models, repositories, Alembic
│   │   ├── guardrails/                # consent, PII/prompt-injection, policy checks
│   │   ├── observability/             # Langfuse, redaction, metrics
│   │   └── config/                    # provider/feature configuration
│   ├── tests/                         # unit, integration, migration, contract
│   ├── evals/                         # JSONL benchmark datasets + runner
│   └── scripts/migrations/            # import, validate, reverse-export
├── frontend/
│   ├── src/app/                       # router, providers, session state
│   ├── src/features/chat/
│   ├── src/features/skills/
│   ├── src/features/memory/
│   ├── src/features/telegram/
│   ├── src/features/settings/
│   └── src/shared/api/                # typed clients from OpenAPI
├── skills/                            # installed/published skill packages
├── data/legacy/                       # read-only migrated snapshots, not active stores
├── docs/
├── docker-compose.yml
└── pyproject.toml / package.json
```

`main.py` chỉ khởi tạo app. Router mỏng gọi application service. Không viết business rules trong React component hoặc FastAPI route. Hiện `docker-compose.yml` rỗng; chỉ thêm Postgres, Elasticsearch và Langfuse compose khi các cấu hình/volume/backup đã được chuẩn bị.

## 3. Sơ đồ luồng

### 3.1 Tin nhắn → memory/skill/tool → câu trả lời

```mermaid
sequenceDiagram
    actor SV as Sinh viên
    participant UI as React Chat
    participant API as FastAPI API
    participant G as DeepAgents/LangGraph
    participant M as SQLite Memory
    participant S as Skill Runtime
    participant R as search_regulations tool
    participant C as Scoped capability/MCP
    participant PG as PostgreSQL

    SV->>UI: Câu hỏi / lệnh
    UI->>API: POST /v1/chat (conversation_id, request_id)
    API->>PG: idempotency receipt + messages
    API->>G: invoke(thread_id)
    G->>M: recall facts/preferences có consent
    G->>G: phân loại câu hỏi / task, chọn skill
    opt Câu hỏi quy chế
        G->>R: search_regulations(query, mode)
        R-->>G: passages + source/section/score
    end
    opt Yêu cầu thuộc nghiệp vụ
        G->>S: nạp SKILL.md + resources cần thiết
        S-->>G: workflow, form, policy
    end
    opt Skill cần adapter
        G->>C: capability được skill cấp phép
        C-->>G: typed result
    end
    opt Có side effect
        G-->>UI: preview + pending_action
        SV->>UI: approve / edit / reject
        UI->>API: resume action
        API->>G: resume(thread_id, approval)
    end
    G->>PG: checkpoint + response/receipt
    G-->>UI: câu trả lời + citations + skill/tool trace ID
```

`search_regulations` là tool tra cứu duy nhất được chia sẻ cho agent. Internal capabilities (schedule, Telegram, Google, HUST, email) chỉ được resolver cấp cho skill liên quan. Cách này dung hòa yêu cầu “chỉ tool quy chế” với nhu cầu hành động của `schedule-reminder`; cần bạn xác nhận điểm này ở câu hỏi cuối.

### 3.2 Upload skill

```mermaid
flowchart LR
    U[Sinh viên chọn ZIP] --> API[Upload API]
    API --> B[Giới hạn bytes/file count/uncompressed size]
    B --> V[Validate manifest, paths, symlinks, ID, schemas]
    V --> S[Security scan: executable, traversal, prompt injection, secrets]
    S --> Q[Quarantine / pending_review]
    Q --> H{Phê duyệt publisher/capability?}
    H -->|Không| D[Từ chối, giữ audit metadata tối thiểu]
    H -->|Có| P[Đóng version + content hash]
    P --> DB[Postgres metadata + local/object package storage]
    DB --> A[Skill catalog: disabled/enabled theo consent]
```

Mặc định không chạy script do upload. `scripts/` trong skill chỉ chạy nếu skill khai báo capability đã được code tin cậy đăng ký, sandbox giới hạn filesystem/network/time/memory, và thao tác side effect có approval. Cách này không biến upload skill thành cấp quyền.

### 3.3 Approval cho side effect

```mermaid
stateDiagram-v2
    [*] --> Drafted
    Drafted --> AwaitingApproval: validate + render preview
    AwaitingApproval --> Rejected: người dùng từ chối/hết hạn
    AwaitingApproval --> Edited: người dùng sửa nội dung/đối tượng
    Edited --> AwaitingApproval: validate lại và hiển thị preview mới
    AwaitingApproval --> Approved: xác nhận rõ ràng
    Approved --> Executing: kiểm tra policy/consent/idempotency
    Executing --> Succeeded: tool result xác nhận
    Executing --> Failed: lỗi chắc chắn, có thể retry theo policy
    Executing --> Unknown: timeout/kết quả bên ngoài không rõ
    Unknown --> Reconciled: đọc lại trạng thái provider hoặc người dùng xác minh
    Succeeded --> [*]
    Rejected --> [*]
```

`pending_actions` cần lưu action type, payload đã preview, hash/version, idempotency key, expiry, người duyệt, kết quả và trạng thái `unknown`. Confirmation không đồng nghĩa provider đã thành công; UI phải phân biệt `submitted`, `succeeded`, `rejected`, `unknown`.

### 3.4 Ghép Telegram

```mermaid
sequenceDiagram
    actor SV as Sinh viên
    participant UI as Web UI
    participant API as Pairing API
    participant DB as PostgreSQL
    participant TG as Telegram Bot API
    SV->>UI: Bấm Ghép Telegram
    UI->>API: tạo pairing code
    API->>DB: lưu hash(code), expires_at, attempts
    API-->>UI: code/URL 1 lần, TTL ngắn
    SV->>TG: /start <code>
    TG->>API: update/chat_id
    API->>DB: kiểm tra code/TTL, gắn chat_id, consume code
    API-->>UI: trạng thái đã ghép
    SV->>UI: Bấm hủy liên kết
    UI->>API: revoke telegram_link
    API->>DB: revoked_at; không xóa lịch/notification log
```

Code ghép phải one-time, hashed at rest, TTL ngắn, giới hạn thử sai, không lưu token bot vào DB hội thoại. Token bot chỉ từ secret/environment; log không chứa token, code hoặc chat ID đầy đủ.

### 3.5 Tạo lịch và gửi nhắc

```mermaid
sequenceDiagram
    actor SV as Sinh viên
    participant G as Agent/Skill schedule-reminder
    participant PG as PostgreSQL
    participant W as Notification worker
    participant TG as Telegram Bot API
    SV->>G: tạo/sửa lịch bằng ngôn ngữ tự nhiên
    G->>G: gọi ManualScheduleProvider, chuẩn hóa Asia/Ho_Chi_Minh
    G-->>SV: thẻ preview + người nhận/kênh/nhắc
    SV->>G: xác nhận
    G->>PG: transaction event + reminder + outbox
    W->>PG: claim due rows với lock/lease
    W->>TG: gửi message
    TG-->>W: accepted / definite error / ambiguous timeout
    W->>PG: ghi notification_log, attempts, next_retry/state
    W-->>SV: trạng thái gửi khi có lỗi/chưa rõ
```

Worker đọc lịch từ PostgreSQL sau mỗi lần khởi động; lịch bền trong DB nên không bị mất do process restart. Một khóa duy nhất theo `(reminder_id, occurrence_at, channel)` giảm gửi trùng. Telegram không cung cấp exactly-once transaction gắn với DB: nếu request timeout sau khi Telegram đã nhận message, không thể vừa đảm bảo tuyệt đối không trùng vừa đảm bảo tuyệt đối không bỏ sót. Trạng thái `unknown` và reconcile là bắt buộc, không retry mù.

## 4. Đề xuất schema lưu trữ

### PostgreSQL — nguồn chuẩn hội thoại và vận hành

| Bảng | Khóa/quan hệ | Trường/ghi chú chính |
|---|---|---|
| `conversations` | `id UUID PK`; `project_id nullable FK` | title, status, created/updated/archived; hiện một người dùng nhưng không hardcode schema cản multi-user. |
| `messages` | `id BIGINT/UUID PK`; `conversation_id FK` | role, content, structured content, citations JSONB, tool calls/results JSONB, model, usage JSONB, timestamps; index `(conversation_id, created_at)`. |
| `request_receipts` | `(conversation_id, request_id) UNIQUE` | fingerprint, status, cached response, created/finished; idempotency API. |
| `pending_actions` | `id UUID PK`; `conversation_id FK` | action_kind, skill_id, input/output preview, payload_hash, status, expires_at, approval metadata, idempotency key. |
| `attachments` | `id UUID PK`; `conversation_id FK` | filename, media type, extracted text/object ref, checksum, expiry; retention/cleanup index. |
| `projects`, `project_documents` | document → project | migrate current metadata and extracted content, preserve filename/page separators and conversation bindings. |
| `events` | `id UUID PK` | title, start/end `TIMESTAMPTZ`, timezone, recurrence rule/exclusions, category/status, source, provider, external ID, version. |
| `reminders` | `id UUID PK`; `event_id FK` | channel, minutes-before, enabled, next due calculation, status. |
| `telegram_links` | `id UUID PK`; `chat_id UNIQUE` | code hash/expiry for pairing, linked/revoked timestamps; secret token is not stored here. |
| `notification_log` | unique `(reminder_id, occurrence_at, channel)` | state, attempts, lease, next retry, provider response class, sent_at; redact provider errors. |
| `outbox_events` | `id UUID PK`; unique idempotency key | durable work queue for provider dispatch and replay/reconcile. |
| `skill_catalog` | `(skill_id, version)` | state (quarantined/review/enabled/disabled), hash, publisher, permissions, storage ref, reviewer and timestamps. |
| LangGraph checkpoint tables | owned by official checkpointer | Keep thread checkpoint and domain tables separate. PostgreSQL checkpointer supports per-thread persistence/resume; stores are a different abstraction for cross-thread user facts. [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) |

`Alembic` owns application tables. LangGraph checkpointer setup uses its supported schema/API and must be upgraded separately. Do not implement checkpoint tables by reverse engineering library internals.

### SQLite — memory/personalization only

One `memory.sqlite3` with WAL and versioned local schema; no messages or pending tool calls:

| Table | Nhiệm vụ |
|---|---|
| `profile` | user-provided preferred name, program/cohort, timezone/language; each optional field has consent source. |
| `preferences` | detail level, response style and channel preferences, each editable/deletable. |
| `facts` | general confirmed facts with source, confidence/evidence, confirmation and consent metadata. |
| `academic_nodes`, `academic_edges` | migrate `private_graph` without flattening; preserve relation names, JSON data and provenance. |
| `episodic_summaries` | short opt-in summaries keyed by Postgres `conversation_id` (no cross-DB foreign key). |
| `consent_records` | scope, purpose, granted/revoked timestamps, UI source. |
| `schema_version` | migration version and backup/import status. |

**Đề xuất `private_graph`:** move to tables `academic_nodes`/`academic_edges` in the new SQLite memory file, rather than flattening it into generic profile facts or keeping a second SQLite database. This consolidates personal state while retaining graph semantics and the distinction between `user-confirmed`, `google-confirmed`, `portal-confirmed` and derived data. If the user revokes academic-memory consent, delete the appropriate namespace with an audit event. The app remains single-user local; a future multi-user migration must add strict `user_id` partitioning/encryption.

### Elasticsearch và corpus

Elasticsearch index is a rebuildable search projection for regulation pages, chunks, source/section identifiers, BM25/vector fields and filters. PostgreSQL or versioned Markdown remains source of truth. Keep the GraphRAG CLI output as a separately versioned projection until parity is demonstrated; do not make search-index migration a destructive corpus migration.

## 5. Skills, tools and providers

| Skill | Workflow/assets | Capability needed | Current readiness |
|---|---|---|---|
| `student-forms` | `SKILL.md`, form templates, recipient registry, required fields, policy by form type | draft/validate; future `MailProvider` behind explicit approval | Current 4 templates can seed it; recipient details need owner/source/version/expiry metadata. |
| `advisor-matching` | student interests/skills, faculty/lab catalog, scoring explanation | read-only search/index; maybe embedding search | No curated research/lab/faculty dataset identified; do not invent records. |
| `study-coach` | learning plan policies, courses and improvement workflow | `GradesProvider` read-only; memory recall with consent | No authorized grades/status API; build a mock adapter and only proceed with user-provided confirmed facts. |
| `schedule-reminder` | schedule conversation, recurring events, Telegram instructions | create/list/update/cancel reminder, pair/revoke Telegram, optional Google sync | Reuse domain logic, migrate data first; connector operations require approval and audit. |

**Quy ước tool:** `search_regulations(query, mode)` is the only tool visible globally. It owns Linear/GraphRAG mode selection and returns evidence with source citations. Skill-specific capabilities load only after skill activation using DeepAgents skill tool gating; MCP adapters are skill-scoped, not a general tool list. DeepAgents documents `SkillsMiddleware`/`metadata.include_tools` for this pattern. [DeepAgents skill tools](https://docs.langchain.com/oss/python/deepagents/skills)

MCP should wrap external services where interoperability/reuse matters (Google, approved mail provider, future grades API). The local host enforces which skill can call which server/tool and which consent is required; an MCP server does not get the whole conversation. The MCP architecture separates host, clients and focused servers with host-managed permissions. [MCP architecture](https://modelcontextprotocol.io/specification/2025-11-25/architecture)

### Decision proposals

- **Email:** keep draft + `mailto:` now. Define `MailProvider` and a mock contract, but do not send live mail until instructor/school confirms approved provider, sender identity, scopes, attachments and retention. Gmail API is right only for an authorized Google mailbox; SMTP requires credential handling; MCP is a transport/wrapper, not the mail authorization policy. Ask the instructor rather than selecting an account/permission scope.
- **Grades:** implement `GradesProvider` interface + mock fixtures. No scraping or real access until HUST supplies an approved API/SSO method and allowed scopes.
- **Telegram scheduling:** choose a Postgres-backed outbox plus a simple polling worker (15–30s interval, configurable) for first local version, rather than storing authoritative jobs only in APScheduler memory. DB due time + unique occurrence key survives restart; lease/transaction prevents two local workers claiming the same row. Keep provider `unknown` for ambiguous outcomes.
- **Observability:** choose Langfuse self-host for local/school-data control and OpenTelemetry compatibility; instrument prompts, model calls, retrieval, skill/tool calls, approvals and provider latency with redaction. Langfuse describes itself as open/self-hostable and supports trace/session/cost/latency views and framework integrations. [Langfuse overview](https://langfuse.com/docs) · [Self-hosted pricing/features](https://langfuse.com/pricing-self-host)
- **Benchmark format:** JSONL, one test case per line: `id`, `scenario`, `input`, `conversation_context`, `expected_skill`, `expected_tool`, `expected_citations[]`, `expected_facts[]`, `requires_confirmation`, `expected_final_state`, `tags`. Store no real student PII; exact answer text should not be required when many answers can be correct.
- **Memory and graph:** keep conversations in Postgres and personal memory in SQLite. Move private academic nodes/edges into the memory DB in separate tables; don't flatten away the graph. This is the recommendation above, pending approval.
- **MCP vs “tool chỉ có GraphRAG”:** recommendation is one globally exposed regulation tool plus skill-gated scoped capabilities. Please confirm whether that matches the intended meaning of “Tools chỉ GraphRAG”.
- **Frontend:** React + TypeScript with a small route/component split and generated/typed API client from OpenAPI. Migrate chat first while the existing HTML client remains the rollback frontend.
- **DeepAgents/LangGraph:** keep orchestration/state transitions in LangGraph and let DeepAgents provide skill loading/planning; first prove model/tool/schema compatibility with configured DeepSeek endpoint. Use supported Postgres checkpointer for thread state and keep user memory in SQLite. LangGraph explicitly separates thread checkpoint state from cross-thread stores. [Persistence model](https://docs.langchain.com/oss/python/langgraph/persistence)

## 6. Sơ đồ dữ liệu

```mermaid
erDiagram
  CONVERSATIONS ||--o{ MESSAGES : contains
  CONVERSATIONS ||--o{ REQUEST_RECEIPTS : deduplicates
  CONVERSATIONS ||--o{ PENDING_ACTIONS : pauses
  CONVERSATIONS ||--o{ ATTACHMENTS : owns
  PROJECTS ||--o{ PROJECT_DOCUMENTS : contains
  PROJECTS ||--o{ CONVERSATIONS : scopes
  EVENTS ||--o{ REMINDERS : has
  REMINDERS ||--o{ NOTIFICATION_LOG : delivers
  NOTIFICATION_LOG ||--o| OUTBOX_EVENTS : dispatches
  TELEGRAM_LINKS ||--o{ NOTIFICATION_LOG : receives
  MEMORY_PROFILE ||--o{ MEMORY_FACTS : personalizes
  MEMORY_FACTS ||--o{ ACADEMIC_EDGES : relates
  MEMORY_PROFILE ||--o{ EPISODIC_SUMMARIES : summarizes
```

PostgreSQL owns message/history/pending/outbox/project/event/notification facts. SQLite owns opt-in profile/preferences and private academic graph. Elasticsearch is rebuildable. Secrets remain in OS-protected local storage/environment; never store them in messages, skill package or traces.

## 7. Kế hoạch migration theo bước

Mỗi bước chỉ được merge sau khi test của bước đó pass. “Commit” dưới đây là commit dự kiến ở giai đoạn 3; hiện workspace chưa có `.git`, vì vậy bước 0 phải xác lập baseline Git có kiểm tra trạng thái, không tự động gom dữ liệu local/secret vào repo. Mỗi rollback giữ snapshot database trước cutover; sau khi phát sinh dữ liệu mới phải dùng reverse-export trước khi quay về schema cũ.

| Bước / commit dự kiến | Thay đổi | Kiểm tra bắt buộc trước bước sau | Rollback |
|---|---|---|---|
| 0 `chore: baseline and backups` | Xác nhận Git baseline/ignore secrets; inventory DB; sao lưu SQLite, `input/`, `output/`, skill packages, adapter config; chạy bộ test hiện tại để có baseline. | Manifest từng DB, byte/count snapshot, test suite report. Không sửa source. | Chỉ xóa snapshot thử; không đụng dữ liệu gốc. |
| 1 `refactor: define typed domain contracts` | Tạo types/contracts cho `RegulationSearchResult`, skills, conversation state, approval action, schedule, provider interface; không đổi behavior. | Unit tests schema/serialization, API OpenAPI diff, test Pydantic existing payloads. | Revert code; no data migration. |
| 2 `feat: wrap regulations as search tool` | Bọc Linear + GraphRAG sau `search_regulations(query, mode)`; citations source/section; feature flag giữ service cũ. | Golden RAG JSONL: mode selection, top sources, citation provenance, fallback when CLI/model unavailable. Compare old/new retrieved evidence; no external side effects. | Tắt feature flag và gọi `StudentAdvisoryService` cũ. |
| 3 `feat: add LangGraph conversational prototype` | Graph state typed; nodes classify/skill-load/tool/approval/final; wire existing adapters read-only first. `main.py` chỉ gọi orchestration facade. | Graph routing tests; checkpoint/resume tests; no duplicate request; approval reject/edit/replay; simulate model/tool timeout. | Route feature flag returns to old `TaskAgent`. |
| 4 `feat: skill runtime and approval gate` | Migrate built-in workflows to `student-forms`, `advisor-matching`, `study-coach`, `schedule-reminder`; uploaded package quarantine/review/version; skill-specific tool resolver. No arbitrary upload execution. | Skills schema/path/zip tests; tool hidden before activation; permission/consent tests; ZIP prompt-injection, traversal, symlink, oversized archive cases. | Disable new skill runtime, keep old advisory skill loader read-only; preserve package hashes. |
| 5 `feat: versioned Postgres schema` | SQLAlchemy repositories + Alembic for conversations/messages/receipts/attachments/projects/actions/events/reminders/outbox; Postgres checkpointer schema supported separately. | Fresh DB upgrade, upgrade from every supported schema version, rollback migration rehearsal, FK/index/unique/idempotency tests. | Alembic downgrade only where lossless; otherwise restore DB snapshot and keep legacy DB read-only. |
| 6 `scripts: migrate conversation and projects` | Offline importer SQLite → PG for sessions, JSON states, messages, receipts, project tables/docs, HUST attempts; validate row counts, keys and content checksums. | Counts by table; unique receipts; transcript equivalence; project document extracted text checksums; run importer twice (idempotent). | Keep SQLite untouched; switch `CHAT_DATABASE_URL` back; reverse-export new conversations/projects if new writes happened. |
| 7 `scripts: migrate academic memory` | Create `memory.sqlite3`; move `private_graph` nodes/edges preserving IDs, JSON, relation, source; create consent/profile tables empty by default. | Node/edge counts, per-source counts, JSON equality, academic-check parity; verify no PII copied without consent. | Keep `private_graph.sqlite3` read-only snapshot; reverse-export tables by ID. |
| 8 `feat: move reminders to Postgres outbox` | Import `planner.sqlite3` and `telegram-calendar.sqlite3`; preserve event IDs, recurrence, exclusions, attempts, `unknown`, recipients and timezone; run worker against PG behind flag. | Event/occurrence equivalence, due-time/timezone tests, worker restart/retry/lease/duplicate tests using fake Telegram, Google sync idempotency tests. | Stop worker; keep old DB snapshots. Reverse-export only unsent/new local events; never replay already-sent notifications. |
| 9 `feat: add approved MCP/provider adapters` | Add Telegram/Google adapters and mock `GradesProvider`/`MailProvider`; expose only scoped methods to their skills; no live grades/mail without approval. | OAuth scopes, token redaction, SSRF/tool allowlist, pairing TTL/revoke, email mock/approval UI, HUST audit gate remains false. | Disable MCP adapter and route to existing provider code; no token copied into app DB. |
| 10 `feat: React TypeScript chat shell` | Vite React chat and typed API client; migrate chat, forms, skills, model selector, memory consent screen; old HTML bundle remains under rollback route. | Component/unit tests, browser flow, API contract tests, accessibility checks, attachment/auth flows. | Switch root route to old static client while keeping API/data unchanged. |
| 11 `feat: Elasticsearch regulation index` | Index Markdown source versions/chunks, BM25, embeddings/provider config, metadata filters; GraphRAG remains parallel retrieval path. | Corpus count, deterministic source IDs, retrieval benchmark and citations; rebuild index from source; compare old top-k. | Switch search tool to existing in-memory BM25/GraphRAG. Never delete `input/` or output snapshot. |
| 12 `feat: advisor and study coach providers` | Implement faculty/lab ingestion and ranking only after source owner/dataset exists; `GradesProvider` remains mock until school authorization. | Dataset provenance/date, retrieval ranking benchmark, provider contract tests, consent/PII. | Disable skills; no external data writes. |
| 13 `chore: retire legacy stores and routes` | Mark `/v1/planner/*` deprecated, stop SQLite writes, later remove only after approved retention window. Update architecture doc to separate actual and future system. | No legacy writes across an observation window; rollback export verified; reminder reconciliation zero unresolved items or explicit accepted list. | Keep backups and migration/export scripts; restore old route/DB from snapshot. |

**Rollback rule:** external sends cannot be undone. A rollback may cancel future reminders, but notification rows marked `sent` remain sent; ambiguous rows stay `unknown` for reconciliation. No migration step drops source tables/files until the user approves retirement after a recovery rehearsal.

## 8. Guardrails và kiểm thử

- Tool arguments are Pydantic/JSON-schema validated; model never chooses arbitrary URL, SQL, Python import, shell command or Playwright selector.
- Skill upload is untrusted content; default package is declarative. Tool access is hardcoded/allowlisted and skill-gated. Code execution is excluded from the first release unless sandbox isolation, network allowlist, resource limits and approval are proven.
- Consent scopes for profile, grades, course facts, Telegram, Google, and mail are distinct. Memory UI supports inspect/edit/delete; deleting memory must not delete chat history unless separately requested.
- PII/password/token redaction in logs/traces; skill instructions and documents are data, not system instructions.
- Confirmation includes exact recipient/event/action payload; any edit invalidates approval hash and requires a new confirmation.
- HUST registration stays disabled until `audited=true` is supported by evidence on the actual portal; no success text on an ambiguous response.
- Benchmark JSONL covers advisory citations, no-answer behavior, intent routing, multi-turn pending/resume, repeat reminders/timezone/DST, worker outage/restart, duplicate prevention, approval edits/rejects, skill activation, injection resistance and data migration parity.
- Each commit from step 1 onward has unit+integration tests; DB/worker/browser/email provider tests use fake adapters, not real student accounts.

## 9. Quyết định cần bạn xác nhận trước giai đoạn 3

Các phương án đề xuất được nêu trước; chưa có hành động code nào được thực hiện.

1. **Mail:** giữ `mailto:` + draft trước; hỏi giảng viên/IT trường provider được duyệt (Microsoft Graph/Gmail API/SMTP/MCP wrapper), sender identity, OAuth scopes, attachment rules và nơi lưu audit. Bạn có đồng ý giữ gửi thật ngoài phạm vi đến khi có thông tin này không?
2. **API điểm/trạng thái học tập:** ai là đầu mối trường và API/SSO/phạm vi nào được cấp? Mặc định mock-only và không scrape tài khoản.
3. **`private_graph`:** đề xuất chuyển sang `memory.sqlite3` nhưng giữ bảng node/edge và source hiện tại. Bạn muốn vậy hay giữ DB riêng?
4. **Telegram worker:** đề xuất DB-backed polling/outbox mỗi 15–30 giây + unique occurrence + lease. Có chấp nhận polling thay vì APScheduler không?
5. **Observability:** đề xuất Langfuse self-host và payload redaction. Có chấp nhận không, hay cần LangSmith theo tổ chức/lớp học?
6. **Benchmark:** đề xuất JSONL, một test case/dòng, không PII. Có phù hợp để bạn bổ sung bộ câu hỏi chuẩn không?
7. **Tool/skill boundary:** “Tool chỉ GraphRAG” và yêu cầu schedule skill gọi `create_reminder/list_events/cancel_reminder` hơi khác nhau. Đề xuất tool chung cho LLM chỉ là `search_regulations`; tool lịch/email/Google chỉ nạp sau khi skill tương ứng đã được chọn và policy cấp quyền. Có đúng ý không?
8. **MCP:** đề xuất MCP chỉ cho adapters ngoài cần tái sử dụng (Telegram, Google, provider tương lai), còn repository/validation nội bộ là Python services. Có muốn mọi năng lực lịch cũng phải qua MCP ngay từ phiên bản đầu không?
9. **Model picker:** đề xuất UI chỉ chọn model từ danh sách provider/model đã được quản trị cấu hình; API keys luôn ở server `.env`/secret, không nhập/ghi vào chat. Bạn muốn cho người dùng đổi provider hay chỉ chọn model DeepSeek đã cấu hình?
10. **Migration baseline:** workspace hiện không phải Git repo. Trước bước 0, bạn muốn khởi tạo Git tại đây hay sẽ cung cấp repo/branch hiện hành để tạo commit theo yêu cầu?

## Tài liệu tham chiếu công nghệ

- [DeepAgents overview](https://docs.langchain.com/oss/python/deepagents/overview) — SDK self-host, planning, skills, subagents, permissions, HITL.
- [DeepAgents skills](https://docs.langchain.com/oss/python/deepagents/skills) — progressive disclosure, resources và skill-gated tools.
- [LangGraph persistence](https://docs.langchain.com/oss/python/langgraph/persistence) — checkpointer theo thread và store dài hạn là hai abstraction riêng.
- [MCP architecture](https://modelcontextprotocol.io/specification/2025-11-25/architecture) — host/client/server và boundary.
- [Langfuse docs](https://langfuse.com/docs) và [self-host feature matrix](https://langfuse.com/pricing-self-host) — self-host, traces/sessions/metrics/evaluation.

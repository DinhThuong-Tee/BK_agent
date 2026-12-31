# MCP server tập trung `mcp_servers` (folder-per-tool)

Chủ dự án yêu cầu ngày 2026-12-16: chuyển logic Python của các skill sang một MCP server riêng, mỗi tool một thư
mục tự chứa; skill chỉ còn `SKILL.md` và `references/`, ghi rõ tool nào gọi ở bước nào. Tài liệu này ghi quyết định,
kiến trúc, chuẩn tool và tiến độ. Phần tab MCP hiện có của app (catalog YAML, duyệt trên trang MCP, server sinh viên
thêm) vẫn ở [mcp_servers.md](mcp_servers.md) cho tới khi đợt chuyển tương ứng xong.

## Quyết định (chủ dự án, 2026-12-16)

| # | Câu hỏi | Chốt |
|---|---|---|
| S1 | Làm tới đâu? | Hướng B: skill không còn `scripts/`; code thành tool hoặc chuyển ra ngoài thư mục skill |
| S2 | Bao nhiêu server, tên gì? | Một server tên `mcp_servers`; agent thấy `mcp__mcp_servers__<tool>`. Thay quyết định M4/M5 (mỗi skill một server) |
| S3 | Giao thức | Giữ bản tự viết, không dùng gói `mcp` / FastMCP |
| S4 | Chạy ở đâu? | Tiến trình riêng. Cổng **8001** cố định (mặc định Claude đề xuất, chủ dự án bảo «tiếp tục» mà không đổi): bận thì báo, không đổi cổng |
| S5 | Client | Hai client: vòng agent của BK-Agent và Claude Code (`claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp`) |
| S6 | Đổi tên tool đổi golden agent prompt? | Được: sinh lại golden và chạy eval trả phí (vẫn hỏi trước lúc chạy lệnh trả phí) |
| S7 | Thêm tool nháp `draft_save_marks`, `draft_timetable_file_refresh`? | Để Claude chọn: **chưa thêm** (thêm hành vi mới, trái «không đổi hành vi nghiệp vụ»); làm đợt riêng sau khi chuyển xong |
| S8 | Thay đổi đang dở | Commit theo nhóm trước khi chuyển (`336cc58` … `18d342a`) |
| S9 | Tool nháp chờ lâu hơn 600 giây (đăng ký: duyệt 3 phút, mỗi «Tiếp tục» tới 15 phút)? | Trần riêng cho tool `approval: draft`: `max_draft_timeout_s` = 3600 giây, vẫn gọi đồng bộ như endpoint MCP cũ của app; tool khác giữ trần 600 (bước 4c) |
| S11 | Chia server thành nhóm nhỏ? (chủ dự án, 2026-12-18) | Có: 7 MCP server con theo chủ đề trong cùng tiến trình `mcp_servers` (cổng 8001 giữ nguyên): `academic` (điểm, tiến độ), `profile` (hồ sơ, trí nhớ), `timetable` (TKB, đăng ký lớp), `calendar` (lịch, nhắc), `campus` (chỉ đường), `documents` (quy chế, đơn từ, tài liệu, dự án), `system` (lõi: `ping`, tuần học, skill). Danh sách, tiêu đề, mô tả và công tắc ở `mcp_servers/servers.yaml` (thay `switches.yaml`); từ 2026-12-29 công tắc ở `data/mcp-switches.json` (D34) |
| S12 | Tên tool agent thấy | `mcp__<server con>__<tool>` (thay `mcp__mcp_servers__<tool>` của S2), cho cả vòng agent của app lẫn agent ngoài; golden agent prompt sinh lại. Eval trả phí của S6 vẫn hỏi trước khi chạy |
| S13 | Thư mục | `mcp_servers/tools/<server con>/<tool>/`; thư mục cha là server con (không còn trường `switch:` trong `tool.yaml`). Tên tool vẫn duy nhất trên cả server (route `/tools/<tool>`). Công tắc «Cho agent ngoài gọi» theo server con; gộp 13 nhóm cũ giữ mọi công tắc đang tắt là tắt, nên cả 7 server con bắt đầu ở tắt; `ping` có `always_callable: true` nên agent ngoài luôn gọi được |
| S14 | Endpoint riêng | Có: `POST /mcp/<server con>` chỉ liệt kê và chỉ gọi tool của server con đó (`initialize` trả tên và lời dẫn của server con); `POST /mcp` vẫn có mọi tool. Trang MCP chép lệnh `claude mcp add --transport http <server con> http://127.0.0.1:8001/mcp/<server con>` cho từng server con, nên tên trong Claude Code khớp `SKILL.md`. Sinh viên không được tạo server trùng tên server con |
| S15 | Agent ngoài kết nối thì dùng dữ liệu của ai? (chủ dự án, 2026-12-25) | Của chính người dùng của agent đó: chỉ dùng code của tool. Tool chia ba nhóm bằng nhãn `data` (`shared`, `caller`, `owner`), thiếu nhãn là `owner`; nhóm `owner` bị chặn với mọi agent ngoài dù công tắc đang bật (`mcp_servers/DECISIONS.md` D32) |
| S16 | Agent ngoài đọc điểm trên cổng trường? (chủ dự án, 2026-12-25) | Được, bằng cửa sổ Chrome mới do BK-Agent mở để người dùng của hệ thống kia tự đăng nhập; không dùng phiên hay dữ liệu của BK-Agent (D33) |
| S17 | Tệp trên máy của sinh viên (`docs/packaging_plan.md` 8g, 2026-12-29) | Server con thứ 8 `files`: `list_files`, `search_files`, `read_file`, `edit_file_copy`, `draft_file_changes`, chỉ khi sinh viên bật công tắc; nhãn `owner` nên agent ngoài không dùng được ([computer_files.md](computer_files.md), `mcp_servers/DECISIONS.md` D35, D36) |
| S10 | `ocr_image` nhận ảnh tới 5 MB (base64 khoảng 7 MB), quá trần tham số 256 KB của server | Tool khai báo `max_input_bytes` riêng trong `tool.yaml`, không vượt `max_tool_input_bytes` = 8.000.000; thân HTTP được nhận tới trần lớn nhất của các tool cộng 4096 byte phong bì, mỗi tool tự kiểm trần của mình (bước 4e) |

Hai mặc định Claude đề xuất, chưa được trả lời riêng, áp dụng cho tới khi chủ dự án đổi: server sinh viên thêm trên
trang MCP chuyển YAML sang `data/mcp_user_servers/` (ở đợt chuyển trang MCP), và chia tool thành «tự chạy / chuyển
tiếp về app» (mục dưới).

Quyết định cũ vẫn giữ: mail không bao giờ là tool MCP (`mail_send.py` prepare → «Xác nhận gửi» → confirm); mọi tác động
ra ngoài qua bản nháp và «Cho phép một lần» mỗi lần; không agent framework trong runtime.

## Kiểm kê (bước 1, tóm tắt)

- `skills/*/scripts/` có khoảng 120 module, 20.400 dòng, chạy **trong tiến trình app**: tool vòng agent, mixin
  TaskAgent, route từ khóa, router FastAPI, worker Telegram, sandbox WASI, bộ truy hồi. 7 module của `app/`/`desktop/`
  và 157 tệp test import thẳng chúng. Không `SKILL.md` nào chạy script bằng python/bash.
- 36 tool MCP đã có (13 server cũ), cộng `ping` mới. 12 tool chỉ mở thẻ chat (`draft_calendar`, `show_directions`,
  `open_*`, `compose_message`, `use_user_skill`, `show_waiting_draft`, `draft_save_marks`,
  `draft_timetable_file_refresh`, `export_class_calendar`) không thành tool MCP vì cần thẻ chat, phiên và
  `draft_hash`.

## Kiến trúc

```
mcp_servers/
  server.py                 # python -X utf8 -m mcp_servers.server → 127.0.0.1:8001
  core/  config errors logging sandbox registry executor jobs upstream protocol
  api/   health (/healthz, /readyz) metrics (/metrics) jobs (/jobs/{id})
  servers.yaml              # 8 server con (S11–S14, S17): tiêu đề, mô tả; công tắc ở data/mcp-switches.json (D34)
  tools/_template/          # *.tmpl, scripts/new_tool.py chép ra
  tools/<server con>/<tool>/  # tool.yaml, handler.py, __init__.py, tests/
  services/<miền>/          # logic thuần chuyển từ skills/*/scripts (wayfinding, study_profile, timetable_lookup)
  scripts/  new_tool, build_skill_map (bước 5; lint ở scripts/lint_skills.py của repo)
  tests/                    # registry, executor, sandbox, upstream, giao thức, server, cấu trúc
  <server>/server.yaml …    # catalog cũ của tab MCP; app/core/mcp/catalog.py bỏ qua thư mục không có server.yaml
```

- `core/` và `api/` không import `app` hay `skills` (test `mcp_servers/tests/test_structure.py`): server là tiến trình
  riêng, gọi app chỉ qua HTTP (`core/upstream.py`).
- Executor là cổng duy nhất: `POST /mcp` (`tools/call`) và `POST /tools/<tool>` đi cùng một đường nên hành vi giống
  hệt nhau.

### Tự chạy hay chuyển tiếp về app (`runs` trong `tool.yaml`)

| `runs` | Khi nào | Tool dự kiến |
|---|---|---|
| `local` | Logic thuần, hoặc chỉ đọc SQLite/tệp | `find_place`, `get_directions`, `next_class`, `plan_classes`, `check_registration`, `read_graph`, `upcoming_deadlines`, `classes_on`, `compare_timetable`, `read_timetable` (4b: chỉ đọc tệp TKB, cache theo giờ sửa tệp), `ocr_image`, `estimate_progress`, `list_user_skills`, `search_project_documents`, `school_week`, `ping` |
| `app` | Cần cửa sổ Chrome của cổng (hồ sơ Chrome bị khóa cho một tiến trình, `qldt_portal.launch_persistent_context`), trạng thái trong bộ nhớ app (bản đọc TKB 30 phút, phiên ẩn của bản nháp, lời gọi chờ duyệt, `scratch` của lượt), hoặc chỉ mục BM25 trong RAM | `get_gpa`, `get_marks`, `get_program`, `read_portal_timetable`, 5 tool nháp, `search_regulations`, `get_source_document`, `read_schedule`, `find_free_slots`, `reminder_channels`, `export_ics`, tool bọc GET (`list_projects`, `get_project`, `list_project_documents`, `list_request_templates`, `read_memory`, `list_skills`) |

## Manifest `tool.yaml`

Bắt buộc: `name` (trùng tên thư mục, snake_case, ≤ 40 ký tự, không `__`), `description` (≥ 20 ký tự: làm gì, khi
nào dùng, khi nào không, skill liên quan), `inputSchema` (JSON Schema 2020-12, gốc `type: object`,
`additionalProperties: false`), `endpoint` (`{method: POST, path: /tools/<tool>}`: route HTTP của server này, không
vào `tools/list`). `handler` mặc định `handler:run`.

Tùy chọn: `title`, `version`, `outputSchema`, `annotations`, `skills` (id skill dạng `wayfinding`, `personal-calendar`),
`timeout_s` (mặc định 30, trần 600), `max_concurrency` (mặc định 4), `async_job`, `supports_dry_run` (cần thuộc tính
`dry_run` boolean), `env_required`, `tags`, `deprecated`, `upstream` (ghi chỗ việc thật chạy). Riêng dự án: `runs:
local | app`, `approval: none | draft` (`draft` không được `readOnlyHint: true`). Trường lạ là lỗi.

Registry: chế độ runtime loại tool lỗi, ghi log và `/readyz` + `ping` liệt kê tool bị loại kèm lý do; `MCP_STRICT=true`
(CI) thì lỗi là dừng khởi động (mã thoát 2).

## Chuẩn tool

- Input: kiểm kích thước (`max_input_bytes` 256 KB, cả header `Content-Length`) rồi schema, trước khi chạy gì.
- Kết quả: `content` (chữ JSON) + `structuredContent`; dài hơn 100.000 ký tự thì ghi đủ vào
  `data/mcp_results/<tool>-<request_id>.json` (xóa sau 24 giờ) và thêm `resource_link`.
- Lỗi nghiệp vụ: `isError: true`, chữ gồm `error_code`, `message`, `hint`, `request_id`. Mã: `INVALID_INPUT`,
  `NOT_FOUND`, `TIMEOUT`, `UPSTREAM_ERROR`, `PERMISSION_DENIED`, `INTERNAL`. Route HTTP trả 422/404/504/502/403/500.
  Tool không có, bị loại, params sai dạng: lỗi JSON-RPC `-32602`. Không lộ stack trace; log ghi đủ.
- Timeout từng tool; tool chạy quá giờ giữ chỗ cho tới khi thật sự xong (không dồn thread). Giới hạn đồng thời
  từng tool (chờ chỗ tối đa 5 giây, rồi `TIMEOUT`).
- Gọi về app: timeout; retry 2 lần có backoff chỉ khi idempotent (GET/HEAD, hoặc handler ghi rõ); circuit breaker
  mở 30 giây sau 5 lỗi liền.
- Tác vụ dài: `async_job` trả `job_id`, xem ở `GET /jobs/{id}` (chỉ trong bộ nhớ).
- Đường dẫn: `context.path(...)` chỉ trong `data/`, chặn `..`, symlink và junction thoát ra ngoài.
- Chỉ máy này: Host phải là `127.0.0.1:8001`/`localhost:8001`; Origin (nếu có) là của server hoặc trang app.
- Log JSON ra stderr (`request_id`, `tool_name`, `duration_ms`, `status`, `error_code`), không ghi đối số hay kết
  quả; stdout không dùng.
- Bí mật chỉ từ biến môi trường (`env_required`), không bao giờ là tham số tool.

## Các lệnh

```powershell
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server                              # chạy server ở 127.0.0.1:8001
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server --stdio                      # stdio (D2)
.\.venv\Scripts\python.exe -X utf8 scripts/lint_skills.py                               # SKILL.md ↔ tool
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider mcp_servers       # test của server
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.new_tool <tool> --skill <id> [--runs app]
```

## Tiến độ

| Bước | Việc | Trạng thái | Ghi chú |
|---|---|---|---|
| 1 | Kiểm kê | xong | Mục «Kiểm kê» |
| 2–3 | Khung: registry, executor, chuẩn lỗi, sandbox, jobs, upstream, giao thức, health/metrics/jobs, `ping`, `_template`, `new_tool.py` | xong | 68 test `mcp_servers/`. Server chạy thật ở 8001; cổng bận thì thoát 1 |
| 4a | Chuyển wayfinding (`find_place`, `get_directions`, `next_class`) | xong | Ba thư mục tool, `runs: local`, characterization test + so tương đương với `api_tools.py` cũ (80 test). Chủ dự án xác nhận (2026-12-16): logic `places`, `graph`, `addresses`, `directions`, `render`, `next_class`, `transfers` chuyển sang `mcp_servers/services/wayfinding/` (không façade; app, `timetable_lookup`, test và tài liệu sửa theo). `skills/wayfinding/scripts/` còn phần app chạy (route từ khóa, `show_directions`, `api_tools.py` deprecated, route ảnh, dọn ảnh, hook) cho đợt 4g. Server còn import code skill ở `next_class`/`transfers` (lịch): ghi trong `SKILL_IMPORTS_LEFT` của `mcp_servers/tests/test_structure.py`, danh sách chỉ được giảm |
| 4b | study_profile, timetable_lookup | xong | Chín tool. `runs: local`: `read_graph`, `check_registration`, `upcoming_deadlines`, `classes_on`, `compare_timetable`, `read_timetable`. `runs: app`: `read_portal_timetable` (`/v1/tools/...`), `draft_portal_timetable_calendar`, `draft_portal_timetable_refresh` (`approval: draft`, qua `POST /mcp/timetable_lookup` của app; `core/forward.py`). Characterization + tương đương cho tool local; tool app chạy thử qua app thật (`tests/core/test_mcp_server_forward.py`). Chủ dự án xác nhận (2026-12-16): `private_graph`, `profile_query`, `course_checks`, `schedule_times` sang `mcp_servers/services/study_profile/`, `lookup`, `saved_days`, `compare` sang `mcp_servers/services/timetable_lookup/` (không façade). Handler không còn import code skill; `SKILL_IMPORTS_LEFT` chỉ còn import tới `academic_registration` (4c) và `personal_calendar` (4d). Các test canh giữ quét code (múi giờ, cắt chữ, gọi model, ghi `portal-confirmed`, xóa hồ sơ) quét thêm `mcp_servers/` |
| 4c | academic_progress, academic_registration | xong | Sáu tool. `runs: local`: `estimate_progress`, `plan_classes`. `runs: app`: `get_gpa`, `get_marks`, `get_program` (`/v1/tools/...`, một lời gọi mỗi lúc, 300 giây) và `draft_registration` (`approval: draft`, qua `POST /mcp/academic_registration`, 3600 giây theo S9). Characterization + tương đương cho tool local; tool app chạy qua app thật (`tests/core/test_mcp_server_forward.py`). Chủ dự án xác nhận (2026-12-16): phần tính CPA của `progress.py` sang `mcp_servers/services/academic_progress/progress.py`, phần đọc bảng điểm tổng hợp trên QLĐT ở lại skill thành `portal_summary.py` (server không kéo `qldt_portal` vào); `class_table`, `timetable` sang `mcp_servers/services/academic_registration/` (không façade). Handler 4c không còn import code skill; `SKILL_IMPORTS_LEFT` chỉ còn `task_registration` (chưa chuyển, mixin của TaskAgent) và `personal_calendar` (4d) |
| 4d | personal_calendar | xong | Sáu tool, đều `runs: app` (app giữ phiên Google, Telegram và kho lịch có worker nhắc): `read_schedule`, `find_free_slots`, `reminder_channels` (`/v1/tools/...`), `export_ics` (`GET /v1/calendar/classes.ics`, GET nên được thử lại), `draft_calendar_change`, `draft_google_copy` (`approval: draft`, qua `POST /mcp/personal_calendar`, 240 giây). Khoảng ngày 1–31 và khung giờ được kiểm trước khi gọi app, cùng lời của app. Schema chặt hơn tool MCP cũ: mục của `events` không nhận khóa lạ, giờ là `HH:MM`. R2: qua MCP mỗi lời gọi có `scratch` riêng, `slot_id` không dùng lại được; mô tả tool bảo gọi `draft_calendar_change` với đúng ngày giờ đã chọn. Test tương đương với tool cũ qua app thật (`tests/core/test_mcp_server_forward.py`). Chủ dự án xác nhận (2026-12-16): `models.py` và phần dựng tệp `.ics` (`ics.py`, gồm `class_events`) sang `mcp_servers/services/personal_calendar/`; route `GET /v1/calendar/classes.ics` ở lại `ics_export.py` của skill (không façade). `SKILL_IMPORTS_LEFT` còn 4 mục: `telegram_calendar` (kho lịch có worker) cho `next_class` và `ics`, `task_registration` cho `lookup` và `compare`; chúng là runtime của app, rời `skills/` ở 4g |
| 4e | custom_skills, document_reader, study_projects, connections, student_workflows | xong | Sáu tool. `runs: local`: `ocr_image` (Tesseract trên máy, `allow_remote=False`; trần tham số riêng 7 MB, S10). `runs: app`: `list_user_skills`, `search_project_documents` (`/v1/tools/...`), `list_projects`, `get_project`, `list_project_documents` (GET `/v1/projects…`, thử lại được). Khác bảng `runs` dự kiến: `list_user_skills` và `search_project_documents` chuyển về app vì đọc cũng ghi DB của app (`sync_folders` ghi bảng skill; kho dự án tạo bảng, chạy migration PostgreSQL khi kết nối): một tiến trình ghi. `project_id` chỉ nhận chữ, số, gạch nối (không ra khỏi đường dẫn). connections và student_workflows chỉ có tool mở thẻ chat, không thành tool MCP. Chủ dự án xác nhận (2026-12-16): `ocr.py` sang `mcp_servers/services/document_reader/ocr.py`, giữ nguyên văn (vẫn báo lỗi bằng `HTTPException` của FastAPI); `attachments.py` (tải tệp trong chat) ở lại app. Handler 4e không còn import code skill |
| 4f | student_qa, student_requests | xong | Ba tool, đều `runs: app`: `search_regulations` (`POST /retrieval`; chỉ mục BM25 + E5 trong RAM của app, GraphRAG gọi model trả phí nên không thử lại; 120 giây), `get_source_document` (`GET /v1/sources/document`, tên tệp kiểm như app: `kb_*.md`), `list_request_templates` (`GET /v1/student-requests`). Mail không thành tool: test `test_no_tool_sends_mail` từ chối thư mục tool có tên mail/send và code import hay gọi tới `mail_send`, `smtplib`, `email.`, `/v1/mail`, Gmail, `message_rules`. Không có logic nào chuyển sang `services/` (cả ba chạy trong app). Tool lõi của app (chủ dự án 2026-12-16: đưa vào ngay, cùng đợt 4f): `school_week` (`runs: local`, gọi `app/core/mcp/core_tools.school_week`, đọc `config/school_calendar.yaml`), `list_skills` (`GET /v1/skills`, app ghi bảng skill khi đọc) và `read_memory` (`GET /v1/memory`) chuyển về app; `skills: []` nên lời dẫn của server xếp chúng vào «Chung». `read_memory` là dữ liệu cá nhân nhất (USER.md): server cũ `bk_memory` mặc định tắt «Cho agent ngoài gọi», server mới thì chưa có công tắc (R6) |
| 4g | Phần không thành tool ra `app/skill_runtime/<skill>/` (mixin, route, router, thẻ chat, mail, sandbox, worker); `scripts/` rời skill | xong | Chạy tự chủ theo mục tiêu 2026-12-16 (chủ dự án: «không xóa script cũ», chuyển ra ngoài skill). Mỗi skill một commit, cả bộ test sau mỗi skill. Không façade: import, chuỗi `mock.patch`, đường dẫn và tài liệu hiện hành sửa cùng commit; tầng import coi `app.skill_runtime.<skill>` là code của skill đó. Thư mục skill chỉ còn `SKILL.md`, `references/` (và `CLAUDE.md` của student_qa); trang Skills hiện đúng thư mục đó (D13). Không có `_deprecated/`: mọi tệp vẫn chạy (D17). Thay đổi chưa commit của một phiên khác ở `calendar_turns.py`, `test_telegram_calendar.py` giữ nguyên ở chỗ mới (D19). `SKILL_IMPORTS_LEFT` còn 4 mục, nay là `app.skill_runtime.*` (kho lịch, mixin đăng ký) |
| 4h | Vòng agent gọi qua HTTP tới 8001; `bk_agent.py` mở/tắt tiến trình MCP; trang MCP đọc server mới | xong (trừ trang MCP: hoãn, `mcp_servers/DECISIONS.md` D24) | Golden agent prompt + eval trả phí (S6), chủ dự án cho phép 2026-12-16 |
| 5 | Lớp 1–5: preflight `ping` trong `SKILL.md`, `skills` của tool, instructions sinh tự động (`protocol.instructions`), `build_skill_map.py`, `lint_skills.py` | xong | Không thêm trường vào frontmatter (D8): bảng nằm ở thân, lint đọc thân. `mcp_servers/scripts/build_skill_map.py` → `mcp_servers/SKILL_TOOL_MAP.md` / `.json`; `scripts/lint_skills.py` (0 lỗi) |
| 6 | Viết lại mọi SKILL.md (bảng bước, bảng lỗi, bảng «script cũ → tool mới») | xong | Mục «MCP server `mcp_servers`» là mục đầu của thân (D15); «Code» và «Tool MCP» cũ rút gọn để dưới `SKILL_VIEW_LIMIT` (D16) |
| 7 | Test: snapshot `tools/list`, regression so với code cũ, E2E hai client, kịch bản server không chạy | xong | `mcp_servers/tests/test_contract.py`, `tests/core/test_mcp_server_e2e.py` (mỗi tool một lần thành công, một lần lỗi có chủ đích; app tắt → `UPSTREAM_ERROR`), `mcp_servers/tests/test_stdio.py` (stdio, tiến trình thật). Regression: `tests/core/test_mcp_server_forward.py` và characterization test từng tool. Không dùng MCP Inspector (D11) |
| 8 | README bàn giao | xong | `mcp_servers/README.md`; theo dõi ở `docs/lich_su/mcp_servers_PROGRESS.md`, `DECISIONS.md`, `RISKS.md`, `docs/lich_su/mcp_servers_BLOCKERS.md` |

## Rủi ro

- R0 (tiêu chí của chủ dự án, 2026-12-16: script dài thành server FastAPI, code hạn chế trong skill để tránh bị chèn mã độc): server không được chạy code nằm trong thư mục skill. Lúc chuyển còn vài import (`SKILL_IMPORTS_LEFT`, chỉ giảm); xong đợt 4g thì danh sách rỗng và `skills/` không còn `.py`. Skill tải lên vẫn chỉ chạy script trong sandbox WASI không mạng; cho script đó gọi API là quyết định riêng của chủ dự án.

- R1: tool `runs: app` chỉ chạy khi app đang chạy; `ping`/`readyz` báo trạng thái app (`app_upstream`).
- R2: `read_schedule`/`find_free_slots` dùng `scratch` của lượt; vòng agent của app giữ bản trong tiến trình, client
  ngoài gọi qua MCP. Lint phải giữ hai đường không lệch.
- R3: thêm một bước loopback cho tool `runs: app` (vài ms).
- R4: đợt chuyển lớn nhất của repo (khoảng 20.000 dòng, 157 tệp test); mỗi đợt một commit, toàn bộ test xanh.
- R5: hai giao thức MCP song song (`app/core/mcp/protocol.py` cho tab MCP, `mcp_servers/core/protocol.py` cho server
  mới) cho tới đợt 4h; chỉ server mới được thêm tool.
- R6 (4b; đóng bằng công tắc theo server cũ, `mcp_servers/DECISIONS.md` D6): app coi server 8001 là agent ngoài. Tool nháp đi qua `POST /mcp/<server>` nên chỉ chạy khi server cũ bật «Cho agent ngoài gọi» (mặc định tắt cho server có dữ liệu cá nhân, chủ dự án 2026-12-11); tool trả PERMISSION_DENIED, không lách. Ngược lại, tool đọc của server mới (`next_class`, `read_graph`, `classes_on`, …) hiện trả dữ liệu cá nhân cho mọi client ở 127.0.0.1:8001, kể cả Claude Code, mà không qua công tắc đó. Cần chốt trước đợt 4h: công tắc nào áp cho server mới, và vòng agent của app (client 1) có đi qua công tắc không. Đợt 2 (D29, D30): server cũ đã gỡ; công tắc thành nhóm trong `mcp_servers/switches.yaml`, tool nháp đi qua `POST /v1/mcp/server/drafts`.

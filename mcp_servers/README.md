# mcp_servers — các MCP server của BK-Agent

Thư mục này chứa các MCP server và MCP tool, tách riêng khỏi `skills/`. Thư mục của một skill chỉ chứa chữ
(`SKILL.md`, `references/`); code của nó ở `app/skill_runtime/<skill>/` và trong server dưới đây. Khi skill cần một tool MCP, `SKILL.md` chỉ ghi tên tool, ví dụ
«Khi sinh viên cần xem điểm thì gọi tool `mcp__sinhvien_infor__get_gpa`». Định nghĩa tool nằm ở đây.

Trang **MCP** của app (`/mcp`) đọc và ghi các tệp trong thư mục này. Bạn cũng có thể sửa tay; tệp lỗi được hiện trên
trang và tool đó không được phục vụ.

## Server `mcp_servers` (bàn giao, 2026-12-16)

Thư mục này đồng thời là package Python của MCP server tập trung `mcp_servers`: một tiến trình riêng, chia thành 7
server con theo chủ đề (`servers.yaml`: `academic`, `profile`, `timetable`, `calendar`, `campus`, `documents`,
`system`; chủ dự án 2026-12-18, D31), mỗi tool một thư mục `tools/<server con>/<tool>/` (`tool.yaml`, `handler.py`,
`tests/`); agent thấy `mcp__<server con>__<tool>`. Thư mục skill (`skills/<skill>/`) chỉ còn `SKILL.md` và
`references/`: việc đọc dùng lại được là tool ở đây, phần app còn chạy trong tiến trình (mixin TaskAgent, route, worker,
thẻ chat, mail, sandbox) nằm ở `app/skill_runtime/<skill>/`. Kế hoạch, chuẩn manifest và mã lỗi:
[docs/mcp_server_plan.md](../docs/mcp_server_plan.md). Theo dõi đợt chuyển: [PROGRESS.md](PROGRESS.md),
[DECISIONS.md](DECISIONS.md), [RISKS.md](RISKS.md), [BLOCKERS.md](BLOCKERS.md). Skill nào gọi tool nào:
[SKILL_TOOL_MAP.md](SKILL_TOOL_MAP.md) (sinh tự động).

```powershell
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server            # HTTP ở http://127.0.0.1:8001/mcp/<server con> (cổng cố định; bận thì thoát 1)
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server --stdio    # stdio: client tự mở tiến trình; tool `runs: app` chỉ chạy khi app mở bằng uvicorn (cửa sổ app đòi mã phiên)
claude mcp add --transport http calendar http://127.0.0.1:8001/mcp/calendar     # nối Claude Code, mỗi server con một lệnh (trang MCP chép sẵn các lệnh này)
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.new_tool <tool> --server <server con> --skill <id-skill> [--runs app]   # thêm tool
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.build_skill_map    # sinh lại SKILL_TOOL_MAP.md / .json
.\.venv\Scripts\python.exe -X utf8 scripts/lint_skills.py                    # SKILL.md ↔ tool khớp nhau
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider mcp_servers   # test của server
```

- **Kiểm tra sống:** `GET /healthz` (tiến trình sống), `GET /readyz` (tool đã nạp, tool bị loại kèm lý do, app ở 8000
  có trả lời không), `GET /metrics`; tool `ping` trả cùng danh sách tool. Mỗi `SKILL.md` bảo client gọi `ping` trước.
- **Hai loại tool** (`runs` trong `tool.yaml`): `local` chạy trong server (logic ở `services/<miền>/`, chỉ đọc tệp và
  SQLite trong `data/`); `app` gọi app BK-Agent ở `127.0.0.1:8000` (cần app đang chạy, không thì `UPSTREAM_ERROR`).
  Tool `approval: draft` chỉ lập nháp: sinh viên duyệt «Cho phép một lần» trên trang MCP của app, mỗi lần.
- **Server con và công tắc:** thư mục cha của tool là server con của nó; `servers.yaml` ghi tiêu đề và mô tả.
  Công tắc «Cho agent ngoài gọi» của từng server con bật tắt ở thẻ server con trên trang MCP và lưu ở
  `data/mcp-switches.json` (D34). Server con chưa bật thì tool trả
  `PERMISSION_DENIED` trước khi chạy (D6, D29, D31); chỉ `ping` (`always_callable: true`) luôn gọi được. `POST
  /mcp/<server con>` chỉ có tool của server con đó; `POST /mcp` có mọi tool người gọi được dùng. Mail không bao giờ là tool (test `test_no_tool_sends_mail`).
- **Agent ngoài dùng code, không dùng dữ liệu của chủ** (chủ dự án 2026-12-25, D32, D33): nhãn `data` trong `tool.yaml`
  quyết định agent ngoài (mọi lời gọi không có khóa của app) làm được gì khi công tắc đã bật.

  | `data` | Agent ngoài | Tool |
  |---|---|---|
  | `shared` | gọi như app | `find_place`, `get_directions`, `search_regulations`, `get_source_document`, `list_request_templates`, `ocr_image`, `read_timetable`, `plan_classes`, `school_week`, `ping` |
  | `caller`, gửi dữ liệu | gửi dữ liệu của người dùng mình trong arguments; BK-Agent không lưu | `estimate_progress`, `check_registration`, `classes_on`, `compare_timetable`, `next_class`, `find_free_slots`, `export_ics` |
  | `caller`, tự đăng nhập | app mở cửa sổ Chrome mới, người dùng của agent đó tự đăng nhập ở trang của Trường; đọc xong xóa | `get_gpa`, `get_marks`, `get_program`, `read_portal_timetable` |
  | `owner` (mặc định khi thiếu nhãn) | không thấy trong `tools/list`, gọi thì `PERMISSION_DENIED` | 20 tool còn lại: hồ sơ, trí nhớ, lịch đã lưu, dự án, danh sách skill, tệp trong thư mục làm việc, mọi tool `draft_*` |

  Tool `caller` có khối `outside` (mô tả, `inputSchema`, `handler` hoặc `sign_in: true`) và hàm `run_outside` trong
  `handler.py`; tool `shared` chỉ có khối đó khi mô tả hay schema cần khác. Trong `run_outside`, chỗ nào mở kho của chủ
  thì bị chặn (`core/owner_data.py`). Test: `tests/test_outside.py` gọi từng tool như người ngoài.
- **Lỗi:** kết quả `isError: true` với `error_code` (`INVALID_INPUT`, `NOT_FOUND`, `TIMEOUT`, `UPSTREAM_ERROR`,
  `PERMISSION_DENIED`, `INTERNAL`), `message`, `hint`, `request_id`; bảng xử lý cho agent nằm trong mỗi `SKILL.md`.
- **Thêm hay sửa tool:** `new_tool.py` → điền `tool.yaml` (mô tả nói khi nào dùng, khi nào không; `skills` ghi skill
  dùng nó; `data` là nhãn ở mục trên) → handler → test trong `tools/<server con>/<tool>/tests/` → thêm dòng vào bảng các bước của `SKILL.md` → chạy
  `build_skill_map`, `lint_skills.py`, rồi sinh lại snapshot hợp đồng (`UPDATE_SNAPSHOT=1`,
  `tests/test_contract.py`; một bản cho app, một bản cho agent ngoài) nếu `tools/list` đổi có chủ ý.
- **Test:** `mcp_servers/` (registry, executor, giao thức HTTP và stdio, công tắc, cấu trúc, snapshot, từng tool) và
  `tests/core/test_mcp_server_e2e.py` (mỗi tool một lần thành công, một lần lỗi có chủ đích, qua MCP tới app thật trong
  tiến trình; app tắt thì tool `runs: app` báo `UPSTREAM_ERROR`), `tests/core/test_mcp_server_forward.py` (tương đương
  với tool MCP cũ).
- **Vòng agent của app** (bước 4h, DECISIONS.md D21–D24, D31): gọi cùng tên `mcp__<server con>__<tool>`; tool đọc thuần
  chạy trên server này qua HTTP với khóa riêng của app (`MCP_APP_KEY`, header `X-BK-Agent-Key`: không bị công tắc
  chặn), tool lập nháp và tool cần giờ của lượt chạy trong app (`app/core/agent/mcp_tools.py`,
  `app/core/mcp/server_link.py`). Vỏ desktop mở server cùng app và tắt khi thoát. Với 26 tool chỉ có ở server, vòng agent đọc mô tả, schema và
  thứ tự từ khối `agent_prompt` của `tool.yaml` (chữ cũ mà eval trả phí đã đo; không có trong `tools/list`, D28). Các thư mục `<server>/server.yaml`
  bên dưới là catalog cũ của tab MCP, giữ cho client ngoài tới đợt sau; catalog bỏ qua thư mục không có
  `server.yaml` (`core/`, `api/`, `tools/`, `services/`, `scripts/`, `tests/`).

## Khái niệm

- **MCP tool** là một lớp bọc quanh một API, để agent dễ gọi: có tên, mô tả (để agent biết khi nào cần gọi) và schema
  đầu vào. Một tool dùng lại được, nhiều agent có thể cùng gọi.
- **MCP server** là một server chứa các MCP tool. Tool của các skill có sẵn đều nằm trong server `mcp_servers`
  (cổng 8001), chia thành 8 server con theo chủ đề (`tools/<server con>/<tool>/`, mỗi server con ở
  `http://127.0.0.1:8001/mcp/<server con>`). Server do sinh viên tự tạo trên trang MCP nằm ở `user_mcp/<server>/` (D34),
  không được trùng tên server con, và được app phục vụ tại `http://127.0.0.1:8000/mcp/<server>`.
- Tên mà agent thấy là `mcp__<server>__<tool>`, ví dụ `mcp__academic__get_gpa`.

## Server của các skill

Từ đợt 2 (DECISIONS.md D30), app không còn server đi kèm: 13 server cũ của tab MCP (`academic_progress`, `bk_agent`,
`bk_memory`, …) và `scripts/sync_mcp_tools.py` đã bị gỡ. Mọi tool của skill có sẵn là tool của server `mcp_servers`;
mô tả và schema mà vòng agent của app dùng nằm trong khối `agent_prompt` của `tool.yaml` (D28). Server
do sinh viên tự tạo nằm ở `user_mcp/<server>/`, ngoài thư mục này (D34); server con của `mcp_servers` (D31) là thư mục
trong `tools/`.

## Bố cục

```
user_mcp/<server>/server.yaml          # title, description, external («Cho agent ngoài gọi», mặc định false), skill (id skill: resource)
user_mcp/<server>/prompts/<lệnh>.yaml  # description, arguments, text: lệnh cố định thành MCP prompt
user_mcp/<server>/tools/<tool>.yaml    # description, method, endpoint, params
user_mcp/<server>/remote_tools.yaml    # chỉ server ngoài app (server.yaml có url:): tool đọc được lần «Làm mới» gần nhất
```

Tên server và tool chỉ gồm chữ thường không dấu, số và dấu `_` đơn, bắt đầu bằng chữ, tối đa 40 ký tự. Ví dụ
`sinhvien_infor`, `get_gpa`. Không có `__`, nên tên `mcp__…__…` luôn tách được.

Một tool:

```yaml
description: Lấy bảng điểm sinh viên      # mô tả để agent biết khi nào gọi
method: GET                               # GET, POST, PUT, PATCH, DELETE
endpoint: /student/get_gpa                # hoặc http://127.0.0.1:8000/student/get_gpa
params:                                   # schema đầu vào
- name: mssv
  type: string                            # string, integer, number, boolean, array (kèm items)
  required: true
  description: Mã số sinh viên
- name: ky
  type: integer
  description: Học kỳ, ví dụ 20251
```

Tham số có tên trùng với `{…}` trong đường dẫn thì điền vào đường dẫn. Các tham số còn lại đi vào query string
(với GET, DELETE) hoặc thân JSON (với các method khác).

## Quy tắc

- **Chỉ API của chính app:** endpoint phải là một route có trong OpenAPI của BK-Agent (`http://127.0.0.1:8000/…`).
  Không gọi ra Internet hay dịch vụ khác trên máy.
- **Không bọc được:** chính MCP (`/mcp`, `/v1/mcp`), chat, gửi mail, chạy script của skill, OAuth và vỏ
  desktop (`app/core/mcp/endpoints.py`).
- **Tool ghi phải được duyệt:** endpoint khác GET là tool ghi, trừ `POST /retrieval` và `POST /v1/tools/…` (chỉ đọc). Mỗi lần gọi, lời
  gọi đó chờ sinh viên bấm «Cho phép một lần» trên trang MCP. Quá 3 phút không duyệt thì lời gọi hết hạn, không gửi
  gì, và agent được báo lại.

- **Server ngoài app:** `server.yaml` có `url:` (https, không user/password, không phải mạng nội bộ) thì đó là MCP server ở ngoài. App
  không phục vụ lại nó; agent của app thấy tool của nó và mỗi lần gọi chờ sinh viên bấm «Cho phép một lần» trong chat.
  Server do agent tự tìm (`MCP_DISCOVERY=true`, `docs/mcp_servers.md`) có thêm `registry:` (tên trong MCP Registry) và
  `offer:` (các tool agent được thấy); app tự ghi hai khóa này.

## Kết nối một agent

```powershell
claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp
```

Code nằm ở `app/core/mcp/`; tài liệu thiết kế ở `docs/mcp_servers.md`.

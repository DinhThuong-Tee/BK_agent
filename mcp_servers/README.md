# mcp_servers — các MCP server của BK-Agent

Thư mục này chứa các MCP server và MCP tool, tách riêng khỏi `skills/`. Thư mục của một skill chỉ chứa chữ
(`SKILL.md`, `references/`); code của nó ở `app/skill_runtime/<skill>/` và trong server dưới đây. Khi skill cần một tool MCP, `SKILL.md` chỉ ghi tên tool, ví dụ
«Khi sinh viên cần xem điểm thì gọi tool `mcp__sinhvien_infor__get_gpa`». Định nghĩa tool nằm ở đây.

Trang **MCP** của app (`/mcp`) đọc và ghi các tệp trong thư mục này. Bạn cũng có thể sửa tay; tệp lỗi được hiện trên
trang và tool đó không được phục vụ.

## Server `mcp_servers` (bàn giao, 2026-12-16)

Thư mục này đồng thời là package Python của MCP server tập trung `mcp_servers`: một tiến trình riêng, mỗi tool một
thư mục `tools/<tool>/` (`tool.yaml`, `handler.py`, `tests/`). Thư mục skill (`skills/<skill>/`) chỉ còn `SKILL.md` và
`references/`: việc đọc dùng lại được là tool ở đây, phần app còn chạy trong tiến trình (mixin TaskAgent, route, worker,
thẻ chat, mail, sandbox) nằm ở `app/skill_runtime/<skill>/`. Kế hoạch, chuẩn manifest và mã lỗi:
[docs/mcp_server_plan.md](../docs/mcp_server_plan.md). Theo dõi đợt chuyển: [PROGRESS.md](PROGRESS.md),
[DECISIONS.md](DECISIONS.md), [RISKS.md](RISKS.md), [BLOCKERS.md](BLOCKERS.md). Skill nào gọi tool nào:
[SKILL_TOOL_MAP.md](SKILL_TOOL_MAP.md) (sinh tự động).

```powershell
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server            # HTTP ở http://127.0.0.1:8001/mcp (cổng cố định; bận thì thoát 1)
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server --stdio    # stdio: client tự mở tiến trình
claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp           # nối Claude Code (HTTP)
claude mcp add mcp_servers -- T:\BK-Agent\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server --stdio   # hoặc stdio
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.new_tool <tool> --skill <id-skill> [--runs app]   # thêm tool
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.build_skill_map    # sinh lại SKILL_TOOL_MAP.md / .json
.\.venv\Scripts\python.exe -X utf8 scripts/lint_skills.py                    # SKILL.md ↔ tool khớp nhau
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider mcp_servers   # test của server
```

- **Kiểm tra sống:** `GET /healthz` (tiến trình sống), `GET /readyz` (tool đã nạp, tool bị loại kèm lý do, app ở 8000
  có trả lời không), `GET /metrics`; tool `ping` trả cùng danh sách tool. Mỗi `SKILL.md` bảo client gọi `ping` trước.
- **Hai loại tool** (`runs` trong `tool.yaml`): `local` chạy trong server (logic ở `services/<miền>/`, chỉ đọc tệp và
  SQLite trong `data/`); `app` gọi app BK-Agent ở `127.0.0.1:8000` (cần app đang chạy, không thì `UPSTREAM_ERROR`).
  Tool `approval: draft` chỉ lập nháp: sinh viên duyệt «Cho phép một lần» trên trang MCP của app, mỗi lần.
- **Công tắc:** mỗi tool (trừ `ping`) ghi `switch: <server cũ>`; khi server đó chưa bật «Cho agent ngoài gọi» trên
  trang MCP, tool trả `PERMISSION_DENIED` trước khi chạy (D6). Mail không bao giờ là tool (test `test_no_tool_sends_mail`).
- **Lỗi:** kết quả `isError: true` với `error_code` (`INVALID_INPUT`, `NOT_FOUND`, `TIMEOUT`, `UPSTREAM_ERROR`,
  `PERMISSION_DENIED`, `INTERNAL`), `message`, `hint`, `request_id`; bảng xử lý cho agent nằm trong mỗi `SKILL.md`.
- **Thêm hay sửa tool:** `new_tool.py` → điền `tool.yaml` (mô tả nói khi nào dùng, khi nào không; `skills` ghi skill
  dùng nó) → handler → test trong `tools/<tool>/tests/` → thêm dòng vào bảng các bước của `SKILL.md` → chạy
  `build_skill_map`, `lint_skills.py`, rồi sinh lại snapshot hợp đồng (`UPDATE_SNAPSHOT=1`,
  `tests/test_contract.py`) nếu `tools/list` đổi có chủ ý.
- **Test:** `mcp_servers/` (registry, executor, giao thức HTTP và stdio, công tắc, cấu trúc, snapshot, từng tool) và
  `tests/core/test_mcp_server_e2e.py` (mỗi tool một lần thành công, một lần lỗi có chủ đích, qua MCP tới app thật trong
  tiến trình; app tắt thì tool `runs: app` báo `UPSTREAM_ERROR`), `tests/core/test_mcp_server_forward.py` (tương đương
  với tool MCP cũ).
- **Vòng agent của app** (bước 4h, DECISIONS.md D21–D24): gọi cùng tên `mcp__mcp_servers__<tool>`; tool đọc thuần
  chạy trên server này qua HTTP với khóa riêng của app (`MCP_APP_KEY`, header `X-BK-Agent-Key`: không bị công tắc
  chặn), tool lập nháp và tool cần giờ của lượt chạy trong app (`app/core/agent/mcp_tools.py`,
  `app/core/mcp/server_link.py`). Vỏ desktop mở server cùng app và tắt khi thoát. Với 26 tool chỉ có ở server, vòng agent đọc mô tả, schema và
  thứ tự từ khối `agent_prompt` của `tool.yaml` (chữ cũ mà eval trả phí đã đo; không có trong `tools/list`, D28). Các thư mục `<server>/server.yaml`
  bên dưới là catalog cũ của tab MCP, giữ cho client ngoài tới đợt sau; catalog bỏ qua thư mục không có
  `server.yaml` (`core/`, `api/`, `tools/`, `services/`, `scripts/`, `tests/`).

## Khái niệm

- **MCP tool** là một lớp bọc quanh một API, để agent dễ gọi: có tên, mô tả (để agent biết khi nào cần gọi) và schema
  đầu vào. Một tool dùng lại được, nhiều agent có thể cùng gọi.
- **MCP server** là một server chứa các MCP tool. Mỗi server ở đây được app phục vụ tại
  `http://127.0.0.1:8000/mcp/<server>` theo giao thức MCP (Streamable HTTP, trả JSON).
- Tên mà agent thấy là `mcp__<server>__<tool>`, ví dụ `mcp__academic_progress__get_gpa`.

## Server của các skill

Mỗi skill có code đọc dùng lại được thì có một server trùng tên thư mục skill: `student_qa`, `personal_calendar`,
`timetable_lookup`, `study_profile`, `academic_progress`, `custom_skills`. Tool của chúng bọc
`POST /v1/tools/<id skill>/<tool>`, chạy đúng code của skill (`Skill.api_tools` trong `app/skill_runtime/<skill>/skill.py`). Tệp tool
sinh bằng `scripts/sync_mcp_tools.py`; sửa mô tả bằng tay thì được, nhưng endpoint và tham số phải khớp code (có test
kiểm). Danh sách đầy đủ ở `docs/mcp_servers.md`.

Server đi kèm app (của các skill, `bk_agent`, `bk_memory`) có `builtin: true` trong `server.yaml`: trang MCP
không xóa được chúng hay tool của chúng, cũng không thêm tool vào chúng (API trả 403); chỉ sửa mô tả và công tắc. `sync_mcp_tools.py` ghi dấu này; trang không bao giờ ghi.

## Bố cục

```
mcp_servers/<server>/server.yaml          # title, description, external («Cho agent ngoài gọi», mặc định false), skill (id skill: resource), builtin (đi kèm app: server và tool không xóa được, không thêm tool)
mcp_servers/<server>/prompts/<lệnh>.yaml  # description, arguments, text: lệnh cố định thành MCP prompt
mcp_servers/<server>/tools/<tool>.yaml    # description, method, endpoint, params
mcp_servers/<server>/remote_tools.yaml    # chỉ server ngoài app (server.yaml có url:): tool đọc được lần «Làm mới» gần nhất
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
- **Không bọc được:** chính MCP (`/mcp`, `/v1/mcp`), chat, gửi mail, chạy script của skill, OAuth, Telegram và vỏ
  desktop (`app/core/mcp/endpoints.py`).
- **Tool ghi phải được duyệt:** endpoint khác GET là tool ghi, trừ `POST /retrieval` và `POST /v1/tools/…` (chỉ đọc). Mỗi lần gọi, lời
  gọi đó chờ sinh viên bấm «Cho phép một lần» trên trang MCP. Quá 3 phút không duyệt thì lời gọi hết hạn, không gửi
  gì, và agent được báo lại.

- **Server ngoài app:** `server.yaml` có `url:` (http/https, không user/password) thì đó là MCP server ở ngoài. App
  không phục vụ lại nó; agent của app thấy tool của nó và mỗi lần gọi chờ sinh viên bấm «Cho phép một lần» trong chat.

## Kết nối một agent

```powershell
claude mcp add --transport http academic_progress http://127.0.0.1:8000/mcp/academic_progress
```

Code nằm ở `app/core/mcp/`; tài liệu thiết kế ở `docs/mcp_servers.md`.

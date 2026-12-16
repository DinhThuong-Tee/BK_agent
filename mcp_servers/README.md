# mcp_servers — các MCP server của BK-Agent

Thư mục này chứa các MCP server và MCP tool, tách riêng khỏi `skills/`. Thư mục của một skill chỉ chứa code của
chính skill đó (`SKILL.md`, `scripts/`, `references/`). Khi skill cần một tool MCP, `SKILL.md` chỉ ghi tên tool, ví dụ
«Khi sinh viên cần xem điểm thì gọi tool `mcp__sinhvien_infor__get_gpa`». Định nghĩa tool nằm ở đây.

Trang **MCP** của app (`/mcp`) đọc và ghi các tệp trong thư mục này. Bạn cũng có thể sửa tay; tệp lỗi được hiện trên
trang và tool đó không được phục vụ.

## Server mới `mcp_servers` (đang chuyển, từ 2026-12-16)

Thư mục này đồng thời là package Python của MCP server tập trung `mcp_servers`: một tiến trình riêng ở
`http://127.0.0.1:8001/mcp`, mỗi tool một thư mục `tools/<tool>/` (`tool.yaml`, `handler.py`, `tests/`). Kế hoạch,
chuẩn manifest, mã lỗi và tiến độ: [docs/mcp_server_plan.md](../docs/mcp_server_plan.md). Các thư mục
`<server>/server.yaml` bên dưới là catalog cũ của tab MCP; catalog bỏ qua thư mục không có `server.yaml` (`core/`,
`api/`, `tools/`, `scripts/`, `tests/`), và chúng được chuyển dần sang `tools/<tool>/`.

```powershell
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.server                                  # chạy server (cổng 8001 cố định)
.\.venv\Scripts\python.exe -X utf8 -m mcp_servers.scripts.new_tool <tool> --skill <id-skill>   # thêm tool từ tools/_template
.\.venv\Scripts\python.exe -X utf8 -m pytest -q -p no:cacheprovider mcp_servers           # test của server
claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp                     # nối Claude Code
```

## Khái niệm

- **MCP tool** là một lớp bọc quanh một API, để agent dễ gọi: có tên, mô tả (để agent biết khi nào cần gọi) và schema
  đầu vào. Một tool dùng lại được, nhiều agent có thể cùng gọi.
- **MCP server** là một server chứa các MCP tool. Mỗi server ở đây được app phục vụ tại
  `http://127.0.0.1:8000/mcp/<server>` theo giao thức MCP (Streamable HTTP, trả JSON).
- Tên mà agent thấy là `mcp__<server>__<tool>`, ví dụ `mcp__academic_progress__get_gpa`.

## Server của các skill

Mỗi skill có code đọc dùng lại được thì có một server trùng tên thư mục skill: `student_qa`, `personal_calendar`,
`timetable_lookup`, `study_profile`, `academic_progress`, `custom_skills`. Tool của chúng bọc
`POST /v1/tools/<id skill>/<tool>`, chạy đúng code của skill (`Skill.api_tools` trong `scripts/skill.py`). Tệp tool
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

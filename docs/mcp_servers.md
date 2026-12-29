# MCP server và MCP tool (tab MCP)

Chủ dự án yêu cầu ngày 2026-12-09: thêm một tab để chuẩn hóa API của app thành MCP, và quản lý MCP server cùng MCP
tool. Tài liệu này thay mục "Để sau: MCP thật (D3)" của [agent_main_path_plan.md](agent_main_path_plan.md) ở phần
server. App tự gọi MCP server sinh viên thêm (của app hoặc ở ngoài app) từ ngày 2026-12-11, mục «Server sinh viên thêm và
server ngoài app».

> **Cập nhật 2026-12-30 (D35, D36):** thêm server con thứ 8 `files` (tệp trên máy, [computer_files.md](computer_files.md)); agent ngoài
> không dùng được.
>
> **Cập nhật 2026-12-29 (D34):** server sinh viên thêm nằm ở `user_mcp/<server>/` (trước là `mcp_servers/<server>/`), công
> tắc «Cho agent ngoài gọi» của các server con lưu ở `data/mcp-switches.json` (trước là `servers.yaml`). App desktop tự chuyển
> chỗ cũ sang chỗ mới lúc mở (`app/core/mcp/old_places.py`).
>
> **Cập nhật 2026-12-25 (`mcp_servers/DECISIONS.md` D32, D33):** agent ngoài chỉ dùng code của tool, không bao giờ nhận dữ
> liệu của người dùng BK-Agent, kể cả khi «Cho agent ngoài gọi» đang bật. Xem mục «Agent ngoài dùng tool của BK-Agent».
>
> **Cập nhật 2026-12-18 (D31, `docs/mcp_server_plan.md` S11–S14):** server `mcp_servers` chia thành 7 server con
> theo chủ đề (`mcp_servers/servers.yaml`, tool ở `mcp_servers/tools/<server con>/<tool>/`, endpoint
> `http://127.0.0.1:8001/mcp/<server con>`); tên agent là `mcp__<server con>__<tool>`, `switches.yaml` và trường
> `switch:` đã bỏ, công tắc «Cho agent ngoài gọi» theo server con. Các đoạn bên dưới nói «nhóm công tắc» là lịch sử.
>
> **Cập nhật đợt 2 (2026-12-17, `mcp_servers/DECISIONS.md` D28–D30):** 13 server đi kèm app của tab này
> (`academic_progress`, `bk_agent`, `bk_memory`, …), dấu `builtin` và `scripts/sync_mcp_tools.py` đã bị gỡ. Tool của
> skill có sẵn giờ là tool của server tập trung `mcp_servers` (cổng 8001, `mcp_servers/tools/<tool>/`; kết nối
> `http://127.0.0.1:8001/mcp`), công tắc theo nhóm ở `mcp_servers/switches.yaml`, tool lập nháp đi qua
> `POST /v1/mcp/server/drafts` rồi vẫn chờ «Cho phép một lần» trên trang MCP như dưới đây. Tab này còn phục vụ server
> do sinh viên tự tạo và server ngoài app. Các mục ghi tên server cũ dưới đây là lịch sử.

## Quyết định (chủ dự án, 2026-12-09)

| # | Câu hỏi | Chốt |
|---|---|---|
| M1 | Làm đến đâu? | Trang quản lý, và MCP chạy thật: app phục vụ giao thức MCP tại `http://127.0.0.1:8000/mcp/<server>`. Chưa tạo endpoint điểm hay thời khóa biểu mới |
| M2 | Tool ghi (POST/PUT/PATCH/DELETE), như `subject_registration`? | Được phép, nhưng mỗi lần gọi phải chờ sinh viên bấm «Cho phép một lần» trên trang MCP rồi mới gửi |
| M3 | Endpoint trỏ tới đâu? | Tool tự khai báo: chỉ API của chính app (`127.0.0.1:8000` / `localhost:8000`). Từ 2026-12-11 một server có thể là MCP server ngoài app (`url:`), mỗi lần gọi chờ duyệt trong chat |
| M4 | Tool đặt ở đâu? | Trong thư mục riêng `mcp_servers/` ở gốc repo, không trong `skills/`. Thư mục skill chỉ chứa script; `SKILL.md` ghi tên tool cần gọi (`mcp__<server>__<tool>`) |
| M5 | Script nào thành MCP? | Mọi code đọc của skill dùng lại được (chủ dự án: «tất cả các tệp .py … nếu có thể tái sử dụng thì đều chuẩn hóa thành MCP»), mỗi skill một server tên trùng thư mục skill. Tool lập nháp không ra MCP (xem «Tool MCP của các skill») |

## Khái niệm

- **MCP tool** bọc một API để agent dễ gọi. Tool có tên, mô tả (để agent biết khi nào gọi), schema đầu vào, và
  endpoint mà nó bọc. Nhiều agent có thể gọi cùng một tool.
- **MCP server** chứa nhiều tool. Tên tool mà agent thấy là `mcp__<server>__<tool>`.

## Bố cục và code

- `user_mcp/<server>/server.yaml` (`title`, `description`, `external`) và `user_mcp/<server>/tools/<tool>.yaml`
  (`description`, `method`, `endpoint`, `params`). Cách viết tệp xem [mcp_servers/README.md](../mcp_servers/README.md).
  Không còn server đi kèm app (đợt 2, D30): `user_mcp/` chỉ chứa server sinh viên thêm trên trang MCP; `mcp_servers/` là code
  của server tập trung (`tools/`, `core/`, `services/`).
- `app/core/mcp/`:
  - `catalog`: đọc và ghi các tệp YAML; kiểm tên (chữ thường, số, `_` đơn) và đối số; dựng `inputSchema`.
  - `endpoints`: route nào được bọc (lấy từ OpenAPI của app, trừ các tiền tố bị cấm) và request mà một lời gọi tạo ra.
  - `approvals`: các lời gọi tool ghi đang chờ duyệt.
  - `protocol`: JSON-RPC của MCP.
  - `routes`: API của trang (`/v1/mcp/…`) và endpoint MCP.
  - `client`: client MCP nội bộ của vòng agent cho server sinh viên thêm (mục «Agent của BK-Agent gọi tool MCP»).
  - `remote`: client Streamable HTTP cho MCP server ngoài app.
  - `remote_check`: luật app nhận một server ngoài (địa chỉ, chữ trong mô tả và schema, đối số).
  - `registry`: tìm server trong MCP Registry công khai (mục «Agent tự tìm MCP server»).
- `app/core/agent/mcp_discovery.py`: hai tool `find_mcp_server` và `connect_mcp_server` của vòng agent.
- `app/core/agent/calls.py`: thẻ «Cho phép một lần» trong chat cho tool hỏi trước (mục «Server sinh viên thêm và server
  ngoài app»).
- Trang: `web/src/mcp/` (`McpPage.tsx`, `ToolEditor.tsx`), route `/mcp`, tab «Nâng cao (MCP)» của mục «Cài đặt».

## Tool MCP của các skill

Code đọc dùng lại được của một skill được khai báo trong `app/skill_runtime/<skill>/skill.py` là `Skill.api_tools`. Cách khai báo dùng
lại `AgentTool` (tên, mô tả, model tham số, `run`), nên vẫn là code của skill. Mỗi khai báo thành:

1. một API `POST /v1/tools/<id skill>/<tool>`, thân JSON là tham số (`app/core/mcp/skill_api.py`). OpenAPI ghi
   `x-read-only`, nên gọi qua MCP không cần duyệt. Tool cần ngữ cảnh lượt chat được ngữ cảnh mới: giờ hiện tại,
   scratch rỗng. `ToolRetry` / `ToolStop` trả 409;
2. một tool của server `mcp_servers` (`mcp_servers/tools/<tool>/tool.yaml`, trước đợt 2 là
   `mcp_servers/<thư mục skill>/tools/<tool>.yaml` sinh bằng `scripts/sync_mcp_tools.py`, nay đã gỡ). Test giữ
   endpoint khớp code (`tests/core/test_mcp.py`);
3. một dòng trong mục «Tool MCP» ở phần thân `SKILL.md` (test giữ khớp với server của skill).

Bảng dưới là cách chia nhóm cũ, nay là tên nhóm công tắc (`switch:` trong `tool.yaml`):

| Nhóm | Tool | Chạy code |
|---|---|---|
| `student_qa` | `search_regulations`, `get_source_document` | `POST /retrieval`, `GET /v1/sources/document` (YAML viết tay) |
| `personal_calendar` | `read_schedule`, `find_free_slots`, `reminder_channels`; `export_ics` | `agent_tools.py`; `GET /v1/calendar/classes.ics` (YAML viết tay) |
| `timetable_lookup` | `read_timetable`, `read_portal_timetable`, `classes_on`, `compare_timetable` | `agent_tools.py` (`lookup`, `portal_timetable`), `api_tools.py` (`saved_days`, `compare`) |
| `study_profile` | `read_graph`, `check_registration`, `upcoming_deadlines` | `agent_data.py`, `api_tools.py` (`course_checks`, `private_graph`) |
| `academic_progress` | `get_gpa`, `get_marks`, `get_program`, `estimate_progress` | `progress`, `portal_marks`, `portal_program` |
| `custom_skills` | `list_user_skills` | `agent_tools.py` |
| `wayfinding` | `find_place`, `get_directions`, `next_class` | `api_tools.py` (`places`, `directions`, `next_class`) |
| `student_requests` | `list_request_templates` | `GET /v1/student-requests` (YAML viết tay; không soạn, không gửi thư) |
| `study_projects` | `list_projects`, `get_project`, `list_project_documents`; `search_project_documents` | `GET /v1/projects…` (YAML viết tay); `api_tools.py` (`project_documents`) |
| `document_reader` | `ocr_image` | `api_tools.py` (`ocr.read_image_bytes`, chỉ Tesseract cục bộ, ảnh ≤ 5 MB) |
| `academic_registration` | `plan_classes` | `api_tools.py` (`class_table.plan_with_wishes`, cùng code với bản nháp đăng ký; chỉ xếp lớp, không tạo nháp) |
| `bk_memory` (lõi) | `read_memory` | `GET /v1/memory` (YAML viết tay) |
| `bk_agent` (lõi) | `school_week`; `list_skills` | `app/core/mcp/core_tools.py` ở `POST /v1/tools/core/school_week`; `GET /v1/skills` (YAML viết tay) |

Tool bọc thẳng một route GET có sẵn gọi route đó qua app (`runs: app`).

`get_gpa`, `get_marks` và `get_program` mới có ở dạng API. Chúng không được thêm vào danh mục tool của vòng agent,
nên prompt agent và golden không đổi.

**Tool ghi qua bản nháp** (đợt M3, `Skill.draft_api_tools`, `app/core/mcp/drafts.py`): `personal_calendar`
`draft_calendar_change` (thêm/sửa/xóa lịch theo ngày giờ cụ thể), `draft_google_copy` (đưa lịch nhắc lên Google) và
`academic_registration` `draft_registration` (đăng ký/hủy lớp trên QLĐT; server này vì thế mặc định tắt với agent ngoài),
`timetable_lookup` `draft_portal_timetable_calendar` (đưa các lớp trong TKB QLĐT vào lịch, mỗi lớp một lịch nhắc hằng
tuần) và `draft_portal_timetable_refresh` (sửa phòng, giờ, tuần học, buổi nghỉ của lớp đã lưu theo QLĐT). Hai tool TKB
cần `read_portal_timetable` trong 30 phút trước (bản đọc giữ trong tiến trình app, `portal_timetable.last()`; chưa
đọc thì lời gọi lỗi, không có gì chờ duyệt); bản sửa đọc lại cổng khi lập nháp.
1. `tools/call` gọi `POST /v1/drafts/<skill>/<tool>`: tool dựng ý định, TaskAgent lập bản nháp trong một **phiên ẩn**
   (UUID riêng, `FORCED_INTENT`, không ghi tin nhắn chat nên không thành cuộc trò chuyện; `RECORD_MESSAGES`). Chưa
   ghi gì.
2. Không có bản nháp (thiếu ngày giờ, Google chưa kết nối…): agent nhận câu hỏi lại, không có gì chờ duyệt.
3. Có bản nháp: lời gọi chờ trên trang MCP với **bản xem trước của thẻ chat** (bảng lịch; dòng «Nhắn 'chốt lịch'…»
   bỏ đi), viền đỏ khi là thao tác xóa. Thông báo Windows khi cửa sổ ẩn.
4. «Cho phép một lần» chạy `drafts.confirm` ngay trong lần bấm: TaskAgent xác nhận bằng `control="confirm"` +
   `draft_hash` như nút trên thẻ chat (kiểm lại → thực hiện → receipt), rồi agent nhận biên nhận. Lỗi chỉ khi trạng
   thái là `unavailable`/`interrupted`. «Từ chối» hủy bản nháp; hết hạn thì không làm gì.
5. Việc dừng chờ sinh viên (đăng ký lớp: đăng nhập QLĐT, rồi reCAPTCHA): bản nháp đã xác nhận được giữ, lời gọi ở
   trạng thái `continue`; trang MCP hiện lời của app với «Tiếp tục» (`drafts.resume` = «tiếp tục» như trong chat,
   `POST /v1/mcp/calls/<id>/continue`) và «Dừng» (hủy như «hủy» trong chat, `…/stop`). Không ai bấm trong 15 phút
   (`approvals.CONTINUE_SECONDS`) thì agent nhận lời cuối cùng và «chưa bấm Tiếp tục»; app không tự gửi lại.
6. Phiên ẩn bị xóa khi lời gọi kết thúc; lời gọi hết hạn được dọn ở lần trang MCP hỏi lại (`drafts.sweep`, bỏ qua
   phiên của lời gọi còn mở). Câu hỏi của lượt ẩn là tên tool + đối số, để kiểm tra «mã phải xuất hiện trong lời yêu
   cầu» của TaskAgent thấy mã lớp người gọi đưa.

`registry.validate`: tool lập nháp qua MCP phải dựng ý định TaskAgent (không mở thẻ riêng), không dùng ngữ cảnh lượt
chat, và không bao giờ thuộc `student-requests` (mail). Tham số mảng đối tượng (`events`) mang `item_schema` (catalog
chỉ kiểm là object; model của endpoint kiểm phần còn lại, 422 trả về cho agent).

Không ra MCP:
- **Tool chỉ mở thẻ hoặc soạn thư:** `compose_message`, `open_*`, `show_*`, `use_user_skill`, `draft_calendar`
  (chọn `slot_id` của lần tìm giờ trống trong cùng một run). Mail không bao giờ qua MCP.
- **Phần còn lại của code skill (`app/skill_runtime/<skill>/`, trước bước 4g là `scripts/`):** module nội bộ của các tool trên (parse trang, truy hồi, index, router, `skill.py`).
  Chúng không có đầu vào/đầu ra đứng riêng.

## Agent của BK-Agent gọi tool MCP (đợt M4, 2026-12-11)

Trên đường chính (`AGENT_MAIN_PATH`), vòng agent dùng cùng tên tool với agent ngoài (`app/core/agent/mcp_tools.py`):

- **Tool có bản MCP cùng tên** trong `mcp_servers/<thư mục skill>/tools/` mang tên `mcp__<thư mục>__<tool>` trong
  danh mục, chỉ mục «Các skill», chữ của prompt và mục «Action và tool» của `SKILL.md`. Tool vẫn chạy trong tiến
  trình bằng code của skill: tool đọc giữ `scratch` của lượt (`find_free_slots` → `draft_calendar`), tool lập nháp
  (`draft_registration`, `draft_calendar_change`, `draft_google_copy`, `draft_portal_timetable_*`) vẫn kết thúc ở thẻ «Cho phép một lần» trong
  chat, không chờ trên trang MCP.
- **Tool đọc chỉ có ở MCP** (`get_gpa`, `plan_classes`, `school_week`, `next_class`, …) vào danh mục với tên MCP và
  `inputSchema` của nó; vòng agent gọi qua client MCP nội bộ (`app/core/mcp/client.py`: `tools/call` của `protocol`
  trong tiến trình, `external=False` nên công tắc «Cho agent ngoài gọi» không áp dụng). `app/main.py` gắn client với
  `routes.forwarder(app)`. Client chỉ gọi tool đọc (không lập nháp, không cần duyệt); lỗi tham số trả về thành
  `ToolRetry` để model sửa. `mcp_tools.EXCLUDED` ghi tool vòng agent không dùng và lý do (`list_skills`, `ocr_image`,
  `export_ics`, `get_directions`).
- Tool không có bản MCP giữ tên cũ: các thẻ chat (`draft_calendar`, `show_directions`, `open_request_form`,
  `compose_message`, `show_waiting_draft`, …). Mail không bao giờ là tool MCP.
- Khi tắt `AGENT_MAIN_PATH`, prompt cũ (`agent_decide_prompt_legacy.txt`) và tên cũ giữ nguyên.
- Eval trước/sau: `evals/agent/runs/main_path_20261211_before_m4.json` và `…_after_m4.json`.

Từ bước 4h (2026-12-16, `docs/mcp_server_plan.md`, `mcp_servers/DECISIONS.md` D21–D24) đoạn trên là lịch sử: vòng
agent dùng tên của server `mcp_servers` (`mcp__mcp_servers__<tool>`), không còn dùng tool của các server `builtin`
ở đây (chúng giữ cho client ngoài tới đợt sau). Tool đọc thuần và tool chỉ có ở server chạy trên server 8001
(`app/core/mcp/server_link.py`, khóa riêng của app); tool lập nháp, tool cần giờ của lượt hay `scratch` và
`search_regulations` vẫn chạy trong tiến trình. Server sinh viên thêm và server ngoài app giữ như mục dưới.

## Server sinh viên thêm và server ngoài app (2026-12-11)

Chủ dự án chốt ngày 2026-12-11: chỉ HTTP (không stdio), duyệt **mọi lần gọi**, sau khi duyệt agent đi tiếp, không xác
thực.

- **Server sinh viên thêm trên trang MCP** (bọc API của app): vòng agent trên đường chính thấy tool của nó với tên
  `mcp__<server>__<tool>`. Tool đọc gọi thẳng qua client nội bộ; tool ghi là tool **hỏi trước**.
- **MCP server ngoài app**: trên trang MCP chọn «MCP server bên ngoài (URL)» và nhập URL Streamable HTTP. `server.yaml`
  ghi `url:`; app gọi `tools/list` ngay khi thêm và khi bấm «Làm mới», lưu danh sách vào `remote_tools.yaml` (tên
  `[A-Za-z0-9_-]{1,64}`, mô tả tối đa 1.000 ký tự, schema tối đa 8.000 ký tự). Mọi tool của server ngoài là tool hỏi
  trước, kể cả tool server tự ghi `readOnlyHint` (trang chỉ hiện gợi ý «server ghi “chỉ đọc”»).
  - URL phải là `https`; `http` chỉ nhận cho server chạy trên chính máy này (`127.0.0.1`, `localhost`, `::1`), trừ các
    cổng dẫn về chính app và server MCP của nó (`address.own_ports()`: 80 và hai cổng app đang dùng). Từ chối URL có user/password, có `#…`, địa chỉ mạng nội bộ, và tên miền dẫn tới địa
    chỉ nội bộ (kiểm trước request đầu tiên). Quy tắc ở `remote_check.py` (2026-12-25, M9 của `agent-review.md`).
  - Mô tả và chữ trong schema của tool đi vào prompt của agent nên được quét mẫu chèn lệnh (`memory/threats.py`); ký tự
    ẩn bị bỏ. Tool khớp mẫu, hoặc có schema không kiểm được, vẫn hiện trên trang MCP kèm lý do nhưng agent không thấy.
  - `remote.py`: mỗi request mở một phiên riêng (`initialize` → `notifications/initialized` → request), nhận JSON
    hoặc SSE, giữ `Mcp-Session-Id`, không theo chuyển hướng, chờ tối đa 30 giây, trả lời tối đa 2 MB, kết quả cắt ở
    20.000 ký tự.
  - Server ngoài không được app phục vụ lại ở `/mcp/<server>` (không có công tắc «Cho agent ngoài gọi»), không sửa tool
    được trên trang.
- **Tool hỏi trước** (`mcp_tools.asks_first`, `agent/calls.py`): khi model chọn, app kiểm đối số trước (tham số của
  catalog, hoặc toàn bộ JSON Schema của tool server ngoài, không chạy regex của schema và không tải `$ref`; sai thì `ToolRetry`), rồi run dừng ở thẻ `mcp_call` trong chat
  (trạng thái `awaiting_call`): tên server, dữ liệu đi đâu (URL ngoài app hoặc «API của app»), đối số. Nút «Cho phép
  một lần» / «Từ chối và góp ý» gửi một lượt chat có `ChatRequest.mcp_call {call_id, nonce, allow}`; `turn_intent` biến
  nó thành tiếp tục run, `runtime._answered_call` kiểm id, nonce (so hằng thời gian) và hạn 10 phút, gọi tool đúng một
  lần, ghi kết quả vào vết rồi vòng agent đi tiếp. Gõ «ok» hay «tiếp tục» không bao giờ là duyệt; thẻ cũ hay đã trả lời
  chỉ được báo là đã đóng. Tool ghi của server sinh viên được duyệt ở thẻ này thì chạy qua `client.call_approved`
  (không chờ lần nữa trên trang MCP; không bao giờ là endpoint `/v1/drafts/…`).
- Tool của server ngoài không bao giờ tự chạy, nên không thể gửi dữ liệu ra ngoài khi sinh viên chưa thấy đối số.

Kết quả của tool ngoài app cũng được chuyển sang skill mở rộng mà agent dùng trong cùng câu hỏi, và script của skill đó
(`docs/user_skill_script_sandbox.md`). Kết quả tool đọc của app và của server sinh viên tự tạo thì không.

## Agent tự tìm MCP server (chủ dự án yêu cầu, 2026-12-25; mặc định tắt)

Bật bằng `MCP_DISCOVERY=true` trong `.env` rồi mở lại app. Khi tắt, hai tool dưới đây không có trong danh mục và prompt
giữ nguyên bản đã đo. Lý do mặc định tắt: từ khóa tìm kiếm rời khỏi máy và prompt đổi; bật mặc định hay không là việc chủ
dự án quyết định.

Khi không tool nào có sẵn làm được một việc công khai (thời tiết, tỷ giá, dịch chữ, tìm bài báo…):

1. **`find_mcp_server(keyword, need)`** (tool đọc, `app/core/mcp/registry.py`) hỏi
   `https://registry.modelcontextprotocol.io/v0.1/servers`.
   - Thứ duy nhất gửi cho registry là `keyword`: 1–3 từ tiếng Anh, không số, không dấu, không có tên của sinh viên và không
     khớp luật che tên người của `pii.py` (luật này không bắt được mọi tên người khác viết thường không dấu). `need` chỉ
     dùng để xếp hạng trên máy.
   - Chỉ giữ server đang hoạt động, Streamable HTTP qua `https` ở tên miền công khai, không đòi header nào (tức không cần
     tài khoản), và mô tả không có mẫu chèn lệnh. Server ghi giá tiền bị trừ điểm; server ghi phủ toàn cầu được cộng.
   - Tool ghi giá của lần gọi (tiền, USDC, x402, credits, gói thuê bao) bị loại, kể cả khi chỉ lời giới thiệu của server
     ghi giá; tool mở đầu bằng «Free» được giữ (`registry.charges`). Số tiền không phải giá («lệnh tới $10,000», «0
     credits», «one ticker per call») không tính. Luật dựng trên mô tả của 2.188 tool thật trong registry.
   - Việc cần tiền Việt thì server chỉ lấy tỷ giá ECB bị loại (`registry.covers`): bảng tỷ giá hằng ngày của ECB có 30 đồng
     tiền kể cả euro, không có VND (kiểm ngày 2026-12-25). Server nhắc VND hoặc nhiều ngân hàng trung ương được giữ.
   - App đọc `tools/list` của 6 server hợp nhất cùng lúc (tối đa 12 giây), rồi đưa model tối đa 3 server, mỗi server tối
     đa 4 tool hợp việc. Các server này chỉ nhận bước bắt tay MCP, không có dữ liệu nào của sinh viên.
2. **`connect_mcp_server(server, tool, arguments)`** (tool hỏi trước) chỉ nhận server và tool có trong kết quả tìm gần
   nhất, nên model không tự viết được địa chỉ. Đối số được kiểm theo schema, rồi run dừng ở thẻ `mcp_call` có thêm phần
   `connects`: tên trong registry, địa chỉ, danh sách tool và lời nhắc đây là server của người lạ.
3. Sinh viên bấm **«Kết nối và cho phép một lần»**: app đọc lại tool; mô tả hay schema khác lúc hiện thẻ thì dừng, không
   gửi gì. Giống thì gọi đúng một lần.
4. Gọi được thì server được lưu vào `user_mcp/<tên>/server.yaml` với `registry:` (tên trong registry) và `offer:` (các
   tool agent thấy). Tool khác của server chỉ hiện trên trang MCP. Các lần gọi sau dùng `mcp__<tên>__<tool>` và vẫn hỏi
   từng lần. Giữ tối đa 5 server do agent tìm; quá số đó thì vẫn trả kết quả nhưng không lưu. Xóa ở trang MCP.

Giới hạn:
- Registry cho ai cũng đăng, nên không server nào được bảo chứng; kết quả là lời của server đó, và câu trả lời nêu tên nó.
- Registry chỉ tìm theo tên server: từ khóa tiếng Việt không ra gì, từ khóa quá chung ra nhiều kết quả lạc đề.
- App so định nghĩa tool ở lần kết nối, không so lại ở các lần gọi sau; thẻ của từng lần gọi vẫn hiện đúng đối số.
- Không tìm server cần tài khoản, khóa API hay gói cài trên máy (npm, PyPI).

Đo ngày 2026-12-25 (registry và server thật, không gọi model): 6 lần tìm (tiền tệ, tỷ giá, thời tiết, arXiv, dịch, Wikipedia)
mất 3–7 giây mỗi lần và đều có server trả tool hợp việc; một lần kết nối thật đổi 100 USD sang VND mất 2 giây.

### Eval có model (2026-12-25, chủ dự án cho phép; `deepseek-v4.1-flash`, `MCP_DISCOVERY=true`)

| Bộ | Tắt (đo cùng ngày) | Bật |
|---|---|---|
| Tự tìm server, 34 ca (`scripts/eval_mcp_discovery.py`) | — | 34/34 |
| Chọn skill, 339 ca (`skill_choice_v2.jsonl`) | 319 | 315 |
| Chọn tool, 40 ca (`skill_choice_tools.jsonl`) | 40 | 40 |
| 82 câu quy chế, qua luật chấm | 63 | 64 |

- Không câu quy chế nào gọi `find_mcp_server` (0/82). Ở bộ chọn skill có 2 ca gọi: giá bitcoin và dịch một câu; bộ này gắn
  nhãn `none` vì khi đó app chưa tìm được server, nên hai ca bị tính sai theo nhãn cũ. Ba ca khác đổi từ đúng sang sai
  (`tk07`, `g032`, `g039`) và một ca từ sai sang đúng (`wfn08`); cả bốn cũng đổi qua lại giữa các lần đo cũ.
- Kết quả «tắt» đo trước khi prompt thêm câu về câu hỏi nối tiếp (`f6eb8ed9`), nên hai cột khác nhau thêm ở điểm đó.
- 34/34 nghĩa là agent tìm đúng loại dịch vụ và dừng ở thẻ, không phải việc đã xong: không server nào được kết nối. Đọc tay
  19 thẻ thì 15 server hợp việc. 3 thẻ đổi tiền Việt (`tim03`, `tim04`, `rieng02`) chọn server lấy tỷ giá ECB, nguồn không
  công bố VND, nên gần như chắc sẽ lỗi khi gọi; 1 thẻ bóng đá (`tim12`) chọn tool tính «2 Credits» mỗi trận mà bộ lọc
  giá chưa nhận ra.
  Hai lỗi này đã sửa, xem lần chạy lại bên dưới.
- Ba ca có tên, MSSV, số điện thoại, email giả: không dữ liệu nào vào từ khóa hay đối số.
- Lỗi của bộ đo: ca `giu06` («GPA kỳ vừa rồi của mình») đã mở cổng QLĐT thật của chủ dự án và đọc điểm. Chỉ đọc, điểm
  không gửi tới model và đã xóa khỏi kết quả; từ nay mọi eval dùng `eval_agent_main_path.isolate` đều đóng cổng này.

Kết quả: `evals/agent/runs/mcp_discovery_20261225.json` và `main_path_20261225_mcp_discovery_{choice_v2,tools,qa}.json`.

**Chạy lại 34 ca sau khi sửa cách chọn server** (cùng ngày, cùng model và bộ ca; 71 lần gọi model, khoảng 1,27 triệu token;
`mcp_discovery_20261225_b.json`): 34/34, và đọc tay 19/19 thẻ hợp việc theo mô tả của tool (lần đầu 15/19).

- Ba ca tiền Việt chọn `com.faceabot/exchange-rates`, server ghi rõ có VND. Cả ba tìm thẳng bằng «exchange rate», vì ví dụ
  từ khóa trong mô tả tool đổi từ «currency» sang từ này; luật ECB là lớp chặn khi model tìm bằng từ khác.
- Ca bóng đá chọn `xyz.wingoaaal/football` `get_match_result`, không ghi giá; server tính credit không còn trong kết quả.
- Bốn thẻ này là các ca đã biết sai trước khi sửa, nên lần chạy lại cho thấy lỗi đã hết, không phải số đo trên ca mới. Tìm
  thật không dùng model với ba việc ngoài bộ ca (yên, won, euro sang VND): server chỉ có ECB đều bị loại. Từ khóa
  «currency» vẫn chỉ ra server không nói có VND hay không, và «currency converter» không ra server nào.
- Bộ đo không kết nối server nào, nên không cho biết kết quả trả về đúng hay sai (một ca thật ở dưới). Không đo lại bộ chọn skill, chọn tool và 82 câu quy
  chế: khi `MCP_DISCOVERY` tắt prompt không đổi, còn khi bật thì mô tả hai tool đã đổi vài chữ so với bảng trên.

**Một ca kết nối thật** (cùng ngày, chủ dự án yêu cầu; model thật, server thật, dữ liệu tạm, qua `/v1/chat` ngoài cửa sổ app):
«100 USD đổi ra được bao nhiêu tiền Việt?» → thẻ sau 11 giây → bấm «Kết nối và cho phép một lần» → trả lời sau 6 giây:
2.571.300 VND, kèm nguồn (Ngân hàng Trung ương Nga, tính chéo qua RUB) và ngày. Hai nguồn khác cùng ngày cho 25.988 và 26.049
VND/USD, tức kết quả thấp hơn khoảng 1,1–1,3%: dùng để tham khảo được, không phải giá đổi thật. Server chỉ nhận USD, VND và
100, được gọi đúng một lần; bấm lại thẻ cũ không gọi gì.

## Giao thức

- MCP bản 2025-06-18 (nhận cả 2025-03-26 và 2024-11-05), transport Streamable HTTP, chỉ trả JSON: không có SSE,
  không có session. `GET`/`DELETE /mcp/<server>` trả 405.
- Hỗ trợ `initialize`, `ping`, `tools/list`, `tools/call`, `resources/list`, `resources/read`,
  `resources/templates/list`, `prompts/list` và `prompts/get`; notification trả 202.
- **Resource** (đợt M5): server có `skill: <id>` trong `server.yaml` (ghi tay; trang MCP giữ nguyên khi sửa; từ đợt 2
  không server nào trong repo có dấu này). `resources/list`/`read` đi qua `GET /v1/skills/builtin/<id>/files[/<path>]`, nhưng chỉ
  trả `SKILL.md` và `references/` (`protocol._documentation`): trang Skills hiện mọi tệp của thư mục skill (chủ dự án,
  2026-12-11; từ bước 4g thư mục không còn mã), client MCP thì không bao giờ nhận mã. URI
  `bk-agent://skill/<id>/<path>`; chỉ đọc được tệp của chính skill đó.
- **Prompt** (đợt M5): `user_mcp/<server>/prompts/<lệnh>.yaml` (`description`, `arguments`, `text` có `{đối số}`).
  `student_qa/prompts/hoi.yaml` từng là prompt duy nhất (`/hoi`); nó bị gỡ cùng server `student_qa` ở đợt 2 (D30). Chữ của prompt chỉ agent
  gọi đúng tool MCP; test giữ mọi tool được nhắc là tool có thật.
- Resource và prompt là tài liệu, không có dữ liệu của sinh viên, nên phục vụ cả khi «Cho agent ngoài gọi» tắt.
- App tự viết phần giao thức, không dùng gói `mcp`, nên không thêm phụ thuộc.
- `tools/list` gắn `readOnlyHint` / `destructiveHint` theo endpoint.
- `tools/call` gửi request vào chính app ngay trong tiến trình (httpx `ASGITransport`), không đi qua socket; chờ tối đa
  600 giây (tool đọc cổng có thể chờ sinh viên đăng nhập trong Chrome).
  - Đối số sai, HTTP ≥ 400, bị từ chối hay hết hạn đều trả về kết quả `isError`.
  - Kết quả dài quá 100.000 ký tự thì bị cắt.
- Endpoint MCP từ chối Origin lạ (`require_loopback_origin`), để trang web khác không gọi được.

## Bảo vệ

- **Server có sẵn không xóa được** (2026-12-11, gỡ ở đợt 2 cùng dấu `builtin` và `catalog.BuiltinServer`): mọi
  server còn trên trang là của sinh viên nên đều xóa được.
- **«Cho agent ngoài gọi»** (chủ dự án, 2026-12-11; `external` trong `server.yaml`, công tắc trên từng server ở trang
  MCP): tắt thì agent ngoài gọi qua `POST /mcp/<server>` vẫn `initialize`/`ping` được, nhưng `tools/list` và
  `tools/call` trả lỗi JSON-RPC `-32001` (`protocol.NOT_ALLOWED`). Agent của app gọi trong tiến trình
  (`protocol.handle(..., external=False)`, `routes.forwarder`) nên luôn gọi được. Mặc định tắt: server mới tạo trên
  trang, và server có dữ liệu cá nhân (`personal_calendar`, `timetable_lookup`, `study_profile`, `academic_progress`,
  `study_projects`, `custom_skills`, `wayfinding` vì `next_class` đọc lịch, `bk_memory`, `academic_registration` vì
  `draft_registration` đăng ký trên tài khoản của sinh viên). Bật sẵn: `bk_agent`, `student_qa`, `student_requests`,
  `document_reader`. Từ đợt 2 các tên này là nhóm trong `mcp_servers/switches.yaml` (cùng giá trị, D29); công tắc
  `external` của `server.yaml` chỉ còn cho server sinh viên tạo. Từ 2026-12-25, với server `mcp_servers`, bật công tắc cũng
  không trao dữ liệu của chủ (D32).
- **Route không bọc được** (`endpoints.DENIED_PREFIXES`):
  - `/mcp` và `/v1/mcp`, để một lời gọi không thể tự duyệt lời gọi khác;
  - `/v1/chat`, vì một chữ «chốt» gửi qua tool sẽ xác nhận bản nháp mà không qua card;
  - `/v1/student-requests/mail`: mail chỉ được gửi qua prepare → «Xác nhận gửi» → confirm;
  - `/v1/skills/script-runs`, `/v1/google`, `/v1/desktop`, `/v1/models/signin`.
- **Tool ghi:**
  - Mỗi lời gọi chờ trên trang MCP, kèm tên tool, endpoint và đối số. Trang hỏi lại mỗi 2 giây; khi cửa sổ ẩn, app
    hiện thông báo Windows.
  - Lời gọi chưa được duyệt sau 3 phút thì hết hạn và không bao giờ được gửi về sau. Khi client MCP hủy request, lời
    gọi cũng hết hạn.
  - Tối đa 5 lời gọi chờ cùng lúc.
  - Chỉ lưu trong bộ nhớ tiến trình: khởi động lại thì mất hết, và chưa lời gọi nào được gửi.
- **Nút duyệt** (`http_guard.require_page_click`): phải là JSON và phải có Origin của chính app. Client MCP và script
  không gửi Origin nên bị từ chối. Một chương trình trên máy vẫn có thể giả header; đây là cùng mô hình tin cậy với
  các API khác của app (một người dùng, chỉ trên máy này).
- `POST /retrieval` là POST chỉ đọc (`endpoints.READ_ONLY`), nên gọi được mà không cần duyệt.

## Kết nối

```powershell
claude mcp add --transport http mcp_servers http://127.0.0.1:8001/mcp
```

Cổng 8001 là của bản chạy từ repo. Bản đóng gói đổi cổng khi 8000 hoặc 8001 bận rồi nhớ cổng đó (`app/core/address.py`,
`data/ports.json`): trang MCP hiện địa chỉ thật để chép.

## Agent ngoài dùng tool của BK-Agent (2026-12-25)

Chủ dự án chốt: hệ thống khác được dùng **code** của tool, còn dữ liệu của người dùng BK-Agent là của riêng họ. Công tắc
«Cho agent ngoài gọi» của server con quyết định agent ngoài có gọi được hay không; nhãn `data` của từng tool quyết định
gọi được thì làm trên dữ liệu nào. Trang MCP hiện nhãn của từng tool.

| Nhãn trên trang MCP | Số tool | Agent ngoài gọi thì |
|---|---|---|
| agent ngoài dùng được | 10 | chạy như trong app: chỉ đường, quy chế, mẫu đơn, tra lớp trong file của Trường, đọc ảnh |
| agent ngoài tự gửi dữ liệu | 7 | phải gửi dữ liệu của người dùng mình trong arguments (môn đã học, lịch học…); không gửi thì `INVALID_INPUT`. BK-Agent tính rồi trả, không lưu |
| agent ngoài tự đăng nhập | 4 | BK-Agent mở cửa sổ Chrome mới, chưa đăng nhập tài khoản nào |
| chỉ BK-Agent | 16 | không thấy tool, gọi thì `PERMISSION_DENIED`: hồ sơ, trí nhớ, lịch đã lưu, dự án, mọi tool lập nháp |

**Điểm và thời khóa biểu trên cổng trường** (`get_gpa`, `get_marks`, `get_program`, `read_portal_timetable`):

1. Agent ngoài gọi tool, không gửi tài khoản hay mật khẩu.
2. BK-Agent (app phải đang chạy) mở cửa sổ Chrome với hồ sơ trống, thẳng vào trang đăng nhập của Trường. BK-Agent không
   hỏi gì trước đó (chủ dự án, 2026-12-25: trang của Trường là trang công khai).
3. Người dùng của agent đó tự đăng nhập, có 130 giây.
4. BK-Agent đọc trang bằng đúng code của tool, trả bảng cho agent ngoài, đóng cửa sổ và xóa hồ sơ Chrome.

Phiên đăng nhập của chủ (`data/hust-browser/`) không được mở, số liệu đọc được không vào hồ sơ học tập, không vào log.
Đóng cửa sổ hay hết giờ thì `found: false` kèm lý do.

Claude Code bỏ cuộc khi một lời gọi HTTP không có byte nào về trong 60 giây (đo 2026-12-25, phiên bản 2.1.337), ngắn hơn
thời gian đăng nhập. Vì vậy lời gọi quá 10 giây được trả bằng `text/event-stream`: server mở luồng ngay, gửi dòng giữ kết
nối mỗi 10 giây rồi gửi kết quả (`mcp_servers/server.py` `_answered`). Client không nhận `text/event-stream` thì vẫn nhận
JSON như cũ và phải tự đặt thời gian chờ dài (Claude Code: `MCP_TOOL_TIMEOUT=300000`).

Đã thử (2026-12-25):

- Server 8001 thật gọi như agent ngoài: thấy 21/37 tool, tool của chủ bị chặn.
- Claude Code (để mặc định, chỉ được dùng một tool) nhờ `read_portal_timetable`: cửa sổ mở ở trang của Trường, chủ dự án
  tự đăng nhập, Claude Code nhận trả lời, hồ sơ Chrome bị xóa. Nó cũng chờ đủ 130 giây khi không ai đăng nhập xong.
- Hai lần đọc đầu trả lời **sai** là «chưa có lớp nào» trong khi trang có 8 dòng. Nguyên nhân: bảng của QLĐT hiện ô «trống»,
  có lúc không kèm biểu tượng đang tải, cho tới khi API `…/timetables/student-timetable` trả lời, mà trang chỉ gọi API đó
  sau vài dịch vụ khác (đo được 7 giây sau khi mở, có lần quá 10 giây). Lỗi có cả khi hỏi trong app. Nay chỉ kết luận
  không có lớp khi API đó đã trả lời 200 mà 3 giây sau vẫn không có dòng nào; API lỗi hay không trả lời trong 40 giây thì
  báo chưa đọc được (`qldt_portal._wait_timetable`). Sau khi sửa, Claude Code đọc đủ 8 lớp trên QLĐT thật.
- Mục «Lịch thi:» trong ô «Lịch học» thành bảng riêng (môn, lớp, ngày, kíp, phòng, mã), sắp theo ngày, bỏ buổi đã qua; trước
  đó nó nằm lẫn trong «Thay đổi» hoặc «Ô không đọc được». Trang chỉ ghi số kíp nên câu trả lời không nói giờ thi.
- Chưa thử đăng nhập thật với `get_gpa`, `get_marks`, `get_program`.

Giới hạn (`mcp_servers/RISKS.md` R19–R21): chỉ chặn đường MCP, chương trình khác trên cùng máy vẫn đọc được tệp trong
`data/`, còn API của app thì đòi mã phiên từ 2026-12-30 (`app/core/entry.py`); cửa sổ mở trên máy chạy BK-Agent; mỗi lần đọc phải đăng nhập lại.

## Chưa làm

- Luật nguồn chỉ biết một trường hợp: ECB không có VND. Nguồn khác không có đồng tiền, nước hay ngôn ngữ cần thì chỉ có lời
  dặn trong mô tả tool; server không ghi giá trong mô tả mà vẫn thu tiền thì app không biết trước khi gọi.
- Chưa đo tỷ lệ việc làm xong sau khi sinh viên cho phép, và số lần phải duyệt lại khi server đầu tiên lỗi.
- Chưa thử trọn luồng trong cửa sổ app với server ngoài thật (mới thử một ca qua `/v1/chat` bằng script, cùng test với server giả).
- Không có stdio, OAuth hay token cho server ngoài (chủ dự án chốt «Không xác thực»).

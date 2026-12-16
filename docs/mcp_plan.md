# Kế hoạch: chuẩn hóa mọi năng lực dùng lại được thành MCP

Trạng thái: **đã duyệt ngày 2026-12-11** (mục 8). M1 xong ngày 2026-12-11 (`connection_status` bỏ: `reminder_channels` đã đọc Google/Telegram, còn route trạng thái của Google, Telegram và mail nằm trong tiền tố cấm). M2 xong ngày 2026-12-11 (`read_memory` ở server riêng `bk_memory` để `bk_agent` vẫn bật được cho agent ngoài; `plan_classes` ở server `academic_registration`); M3 xong ngày 2026-12-11: ghi lịch (`draft_calendar_change`, `draft_google_copy`), rồi đăng ký/hủy lớp (`draft_registration`) với «Tiếp tục»/«Dừng» trên trang MCP, rồi lưu TKB từ cổng (`draft_portal_timetable_calendar`, `draft_portal_timetable_refresh`). M5 xong ngày 2026-12-11 (resource SKILL.md/references qua API tệp skill, 10 prompt cho lệnh cố định). M4 xong ngày 2026-12-11 (chủ dự án cho chạy eval): trên đường chính tool có bản MCP mang tên `mcp__<thư mục>__<tool>` nhưng vẫn chạy code của skill trong tiến trình (tool lập nháp vẫn dừng ở thẻ chat), tool đọc chỉ có ở MCP gọi qua client nội bộ `app/core/mcp/client.py`; prompt cũ (`agent_decide_prompt_legacy.txt`) không đổi vì đường cũ giữ tên cũ; chi tiết và eval trước/sau ở `docs/mcp_servers.md`. Sau kế hoạch, cũng ngày 2026-12-11: vòng agent thấy tool của server sinh viên thêm, và app nhận MCP server ngoài app qua HTTP, mỗi lần gọi duyệt trong chat (`docs/mcp_servers.md`, mục «Server sinh viên thêm và server ngoài app»). Viết ngày 2026-12-11, sau yêu cầu «chuẩn hóa tất cả những thứ có thể
thành MCP». Đã xong trước kế hoạch này: tab MCP, `mcp_servers/`, và 12 tool đọc của 6 skill (`docs/mcp_servers.md`,
commit `7097d67`, `a702c47`).

## 1. Mục tiêu

MCP thành **cửa chung** cho mọi năng lực của skill:
- Năng lực nào có đầu vào và đầu ra đứng riêng được thì là một tool MCP trong `mcp_servers/<skill>/`.
- Thư mục skill chỉ chứa code. `SKILL.md` ghi tên tool cần gọi.
- Agent ngoài (Claude Code…) và agent của chính BK-Agent gọi cùng một bộ tool.

Các ràng buộc đã chốt vẫn giữ nguyên:
- Mọi việc có tác động ra ngoài đều cần sinh viên duyệt từng lần.
- Mail chỉ gửi qua «Xác nhận gửi».
- Không dùng agent framework.
- Cổng 8000.
- Tool chỉ bọc API của chính app.

## 2. Hiện trạng

| Đã có | Còn thiếu |
|---|---|
| 12 tool đọc: tra quy chế, đọc lịch, giờ trống, kênh nhắc, TKB (file và QLĐT), hồ sơ, GPA, điểm, CTĐT, ước tính CPA, skill mở rộng | Đọc: chỉ đường, lớp tiếp theo, lịch học theo ngày, đối chiếu TKB, kiểm tra đăng ký, mẫu đơn, dự án, trạng thái kết nối, tuần học, OCR… |
| Tool ghi tự khai báo trên trang MCP được duyệt từng lần, nhưng chỉ «chuyển tiếp request» | Chưa có tool ghi nào của skill: lịch, đăng ký lớp, hồ sơ, dự án |
| Agent ngoài gọi được | Agent của BK-Agent vẫn gọi hàm trực tiếp (`Skill.agent_tools`), không qua MCP |
| Chỉ có tool | Chưa có MCP resource (SKILL.md, references) hay prompt |

## 3. Danh mục ứng viên

Ký hiệu:
- **Cách làm:**
  - *YAML* = API đã có, chỉ cần viết tệp tool.
  - *api_tools* = khai báo `Skill.api_tools` bọc hàm có sẵn.
  - *tách* = phải tách hàm khỏi TaskAgent hoặc lệnh trước.
- **Loại:**
  - Đ = đọc.
  - G = ghi: chờ duyệt, xem mục 4.

### 3.1 Đọc (đợt M1, không đổi hành vi app)

| Server | Tool | Loại | Code | Cách làm |
|---|---|---|---|---|
| `wayfinding` | `find_place` (tòa, phòng → vị trí, tầng, cổng gần nhất) | Đ | `places.find`, `directions.where` | api_tools |
| `wayfinding` | `get_directions` (đường đi bằng chữ + link Google Maps, không ảnh) | Đ | `directions.answer` | api_tools |
| `wayfinding` | `next_class` (buổi học sắp tới có phòng) | Đ | `next_class.find` | api_tools |
| `timetable_lookup` | `classes_on` (hôm nay / mai / tuần N / dd/mm, như khi hỏi «hôm nay học gì») | Đ | `saved_days.answer` | api_tools |
| `timetable_lookup` | `compare_timetable` (lớp đã lưu lệch file TKB, như khi nhờ đối chiếu TKB) | Đ | `compare.answer` | api_tools |
| `personal_calendar` | `export_ics` (tệp .ics các lớp) | Đ | `GET /v1/calendar/classes.ics` | YAML |
| `study_profile` | `check_registration` (tiên quyết, điểm, trần tín chỉ của danh sách môn) | Đ | `course_checks.academic_check` | api_tools |
| `study_profile` | `upcoming_deadlines` (hạn trong 3 ngày tới) | Đ | `profile_query.upcoming_deadline_edges` | api_tools |
| `student_requests` | `list_request_templates` (mẫu đơn, nơi nộp, người nhận) | Đ | `GET /v1/student-requests` | YAML |
| `student_qa` | `get_source_document` (toàn văn văn bản được dẫn) | Đ | `GET /v1/sources/document` | YAML |
| `study_projects` | `list_projects`, `get_project`, `list_project_documents` | Đ | `GET /v1/projects…` | YAML |
| `study_projects` | `search_project_documents` (đoạn tài liệu dự án khớp câu hỏi) | Đ | `project_documents.relevant_chunks` | api_tools |
| `connections` | `connection_status` (Google, Telegram, hộp thư đã kết nối chưa) | Đ | các `GET …/status` | YAML ×3 hoặc api_tools gộp |
| `document_reader` | `ocr_image` (ảnh base64 → chữ; chỉ Tesseract cục bộ, không bao giờ model thị giác) | Đ | `ocr.read_image_bytes(allow_remote=False)` | api_tools (giới hạn 5 MB) |
| `academic_registration` | `plan_classes` (chọn lớp không trùng lịch cho danh sách học phần, từ file TKB) | Đ | phần chọn lớp trong `task_registration` | **tách** |
| `bk_agent` (lõi) | `school_week` (ngày ↔ tuần năm học, ngày nghỉ) | Đ | `app/core/school_calendar` | api_tools của lõi (route riêng, cùng `/v1/tools`) |
| `bk_agent` (lõi) | `list_skills` (skill tích hợp + mở rộng) | Đ | `GET /v1/skills` | YAML |
| `bk_agent` (lõi) | `read_memory` (USER.md / MEMORY.md) | Đ | `GET /v1/memory` | YAML, **chờ chốt Q3** |

Tổng cộng khoảng 20 tool đọc mới. Mỗi tool cần: hàm `run` nhận model tham số, khai báo trong `api_tools`, chạy
`scripts/sync_mcp_tools.py` (gỡ ở đợt 2, `mcp_servers/DECISIONS.md` D30) để sinh YAML, thêm dòng vào mục «Tool MCP» của `SKILL.md`, và có test gọi qua MCP.

### 3.2 Ghi (đợt M3, qua bản nháp + duyệt)

| Server | Tool | Việc | Ghi chú |
|---|---|---|---|
| `personal_calendar` | `add_event`, `change_event`, `delete_event`, `copy_to_google` | Ghi lịch, ghi Google | Dùng lại `draft_calendar*` và `draft_google_copy` |
| `timetable_lookup` | `timetable_into_calendar`, `refresh_timetable` | Đưa lớp QLĐT vào lịch | `draft_portal_timetable_*` |
| `academic_registration` | `register_classes`, `cancel_classes` | Đăng ký/hủy lớp trên QLĐT | Sinh viên vẫn tự đăng nhập và tích reCAPTCHA trong Chrome |
| `study_profile` | `save_facts`, `delete_facts`; `academic_progress.save_marks` | Ghi hồ sơ trên máy | |
| `study_projects` | `create_project`, `delete_project` | Ghi trên máy | |

**Không bao giờ ra MCP** (ràng buộc của repo):
- Gửi mail và soạn thư (`mail_send`, `compose_message`): mail chỉ đi qua «Xác nhận gửi».
- Chat (`/v1/chat`).
- Chạy script của skill mở rộng.
- OAuth, Telegram, vỏ desktop.
- Tool mở thẻ (`open_*`, `show_*`): chúng chỉ có nghĩa trong chat.

### 3.3 Không chuẩn hóa: module nội bộ, không có đầu vào/đầu ra đứng riêng

- `student_qa`: `indexing/*`, `regulations/*` (bên trong của `search_regulations`), `service`, `runtime_service`,
  `telemetry`, `links`, `orchestrator`, `ambiguity`.
- Mọi `skill.py`, `routing.py`, `task_*.py` (mixin của TaskAgent), `calendar_turns`, `calendar_preview`.
- Bộ đọc trang và parser: `portal*.py`, `qldt_portal`, `sis_pages`, `class_table`, `timetable`.
- `telegram_calendar` (worker), `google_mirror`, `mail_providers`, `sandbox*`, `skill_package`, `skill_router`,
  `graph`, `render`, `transfers`.

Các module này được dùng *bên trong* tool ở 3.1 và 3.2.

## 4. Tool ghi: thiết kế

Hiện tại tool ghi trên trang MCP chỉ chờ duyệt rồi chuyển tiếp request. Với việc của skill, như thế chưa đủ. Bản nháp
của TaskAgent còn có bước kiểm lại (lịch trùng, lớp đầy…), và mỗi lần thực hiện sinh một receipt. Kế hoạch:

1. `tools/call` chạy tool lập nháp đã có (`AgentTool` có `drafts`), không thực hiện gì.
2. Trang MCP hiện **đúng phần xem trước của thẻ chat**: bảng lịch, lớp sẽ đăng ký, cảnh báo.
3. Sinh viên bấm «Cho phép một lần». App đi đúng đường của chat: kiểm lại → thực hiện → receipt.
4. Agent nhận receipt, hoặc lý do bị từ chối hay hết hạn.

Cách làm: mỗi lời gọi MCP có một phiên ẩn `mcp-<id>` để TaskAgent giữ bản nháp. Xác nhận dùng
`TaskAgent.confirm` như khi sinh viên bấm trên thẻ chat, nên không có đường thực hiện thứ hai.

Cần một bước thử trước (spike): TaskAgent có chạy được ngoài một lượt chat có `session_id` thật không. Đăng ký lớp
còn cần cửa sổ Chrome QLĐT và reCAPTCHA, nên thời gian chờ của lời gọi phải dài, khoảng 10 phút.

**Kết quả thử (2026-12-11, đọc code, chưa sửa gì):**

- `TaskAgent.handle` chạy được với một phiên UUID riêng: nó chỉ cần `session_id` + `request_id`, nhận ý định dựng sẵn
  qua `FORCED_INTENT`, và xác nhận bằng `control="confirm"` + `draft_id` + `draft_hash` như nút trên thẻ chat. Không
  cần đường thực hiện thứ hai.
- `draft_calendar` không dùng nguyên được: nó nhận `slot_id` của lần `find_free_slots` trước *trong cùng một run*
  (`work`/scratch). Qua MCP mỗi lời gọi là một run mới, nên tool ghi lịch cho MCP phải nhận giờ cụ thể (ngày, giờ bắt
  đầu/kết thúc) và để TaskAgent kiểm trùng lịch như khi sinh viên gõ.
- `draft_registration`: sau «Cho phép một lần» còn bước đăng nhập và reCAPTCHA trong Chrome rồi «tiếp tục». Trang MCP
  cần thêm nút «Tiếp tục» cho lời gọi đang chạy, hoặc lời gọi MCP trả «đang chờ sinh viên trên cổng» và một tool đọc
  kết quả sau.
- Hầu hết tool còn lại có `drafts` chỉ mở thẻ (`open_*`, `show_*`, `compose_message`, `use_user_skill`): không ra MCP.
- Còn ghi được qua MCP: tạo/sửa/xóa lịch (`calendar_add/update/delete`), chép sang Google, lưu TKB từ cổng, đăng
  ký/hủy lớp. Mail không bao giờ.

## 5. Agent của BK-Agent gọi qua MCP (đợt M4)

Hiện tại `app/core/agent/tools.py` lấy tool từ `Skill.agent_tools` và gọi hàm trực tiếp. Muốn «skill chỉ ghi tên tool
MCP» đúng nghĩa thì:

- **Danh mục tool của vòng agent:** lấy từ `mcp_servers/` qua một client MCP nội bộ (`tools/list` và `tools/call` của
  `app/core/mcp/protocol` trong tiến trình, không qua socket).
- **Tên tool trong prompt:** đổi thành `mcp__<server>__<tool>`. Tool lập nháp vẫn kết thúc ở thẻ chat như cũ.
- **`SKILL.md`:** mục «Action và tool» ghi tên MCP; `skill_view` trả về các tên đó.
- **Hệ quả:** prompt của agent đổi, nên golden `agent_system_prompt.txt` và `agent_decide_prompt_legacy.txt` phải sinh
  lại. Theo quy tắc repo, việc đó cần một lần eval/probe trả phí (`eval_agent_main_path.py --with-model`, khoảng 600
  lần gọi model). **Chờ chốt Q2.**

## 6. MCP resource và prompt (đợt M5, tùy chọn)

- **resource:** mỗi server mở `SKILL.md` và `references/*.md` của skill (`resources/list`, `resources/read`). Agent ngoài
  đọc được cách dùng mà không cần repo.
- **prompt:** lệnh cố định (nay chỉ còn `/hoi`) thành MCP prompt có tham số.

## 7. Lộ trình

| Đợt | Nội dung | Đổi hành vi app? | Trả phí? | Ước lượng |
|---|---|---|---|---|
| M1 | ~20 tool đọc mục 3.1, trừ `plan_classes` và `read_memory`; tool lõi `bk_agent`; test cho từng tool | Không | Không | 1–2 phiên |
| M2 | Tách `plan_classes` khỏi TaskAgent; công tắc bật/tắt từng server trên trang MCP (Q3) | Không | Không | 1 phiên |
| M3 | Thử TaskAgent với phiên ẩn, rồi tool ghi mục 3.2 với xem trước trên trang MCP, kiểm lại, receipt | Có (trang MCP có thẻ duyệt mới) | Không | 2–3 phiên |
| M4 | Vòng agent dùng client MCP nội bộ; SKILL.md ghi tên MCP; sinh lại golden | Có (prompt agent) | **Có**: eval trước và sau | 2 phiên + eval |
| M5 | Resource và prompt | Không | Không | 1 phiên |

Mỗi đợt xong thì cập nhật `docs/mcp_servers.md`, tracker (`docs/bk_agent_progress.md`), chạy đủ pytest và vitest, rồi
commit.

## 8. Quyết định (chủ dự án, 2026-12-11)

- Làm cả M1 → M5. Eval trả phí của M4 vẫn hỏi lại ngay trước khi chạy (CLAUDE.md).
- Q1: duyệt tool ghi trên trang MCP, xem trước giống thẻ chat, có thông báo Windows khi cửa sổ ẩn.
- Q3: công tắc «Cho agent ngoài gọi» cho từng server, mặc định tắt với server có dữ liệu cá nhân; agent của app
  luôn gọi được.
- Q2, Q4, Q5: theo đề xuất bên dưới.

| # | Câu hỏi | Đề xuất |
|---|---|---|
| Q1 | Làm tool ghi (M3) không? Duyệt ở đâu? | Làm. Duyệt trên trang MCP với xem trước giống thẻ chat, và cũng hiện ở chat đang mở |
| Q2 | Cho vòng agent của app gọi qua MCP (M4), kèm eval trả phí trước và sau? | Làm sau M1–M3, khi danh mục tool đã ổn định |
| Q3 | Dữ liệu cá nhân (bộ nhớ, hồ sơ, điểm, lịch) qua MCP cho agent ngoài? | Thêm công tắc «Cho agent ngoài gọi» cho từng server, mặc định **tắt** với server có dữ liệu cá nhân; agent của app luôn gọi được |
| Q4 | `ocr_image` nhận ảnh qua MCP? | Có, chỉ Tesseract cục bộ, tối đa 5 MB, không bao giờ gửi ảnh cho model thị giác |
| Q5 | Đổi tên server theo việc (như `sinhvien_infor`) hay giữ theo thư mục skill? | Giữ theo thư mục skill: một skill một server, dễ kiểm bằng test |

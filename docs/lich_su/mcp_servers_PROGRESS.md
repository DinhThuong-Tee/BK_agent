# Tiến độ chuyển skill sang MCP server `mcp_servers`

Kế hoạch: [docs/mcp_server_plan.md](../mcp_server_plan.md). Quyết định tự chọn: [DECISIONS.md](../../mcp_servers/DECISIONS.md).
Rủi ro, bug: [RISKS.md](../../mcp_servers/RISKS.md). Bị chặn: [BLOCKERS.md](mcp_servers_BLOCKERS.md).

Cột: **Tool** = tool.yaml + handler + test trong `tools/<tool>/`; **E2E** = test qua app thật
(`tests/core/test_mcp_server_forward.py`) hoặc tương đương với code cũ; **SKILL.md** = preflight `ping`, bảng bước có
tên tool đầy đủ, bảng xử lý `error_code`, bảng «script cũ → tool mới»; **Lint** = `scripts/lint_skills.py` qua;
**scripts/** = thư mục `scripts/` đã rời skill.

| Skill | Tool | Tool | E2E | SKILL.md | Lint | scripts/ |
|---|---|---|---|---|---|---|
| wayfinding | find_place, get_directions, next_class | [x] | [x] | [x] | [x] | [x] |
| study_profile | read_graph, check_registration, upcoming_deadlines | [x] | [x] | [x] | [x] | [x] |
| timetable_lookup | read_timetable, classes_on, compare_timetable, read_portal_timetable, draft_portal_timetable_calendar, draft_portal_timetable_refresh | [x] | [x] | [x] | [x] | [x] |
| academic_progress | estimate_progress, get_gpa, get_marks, get_program | [x] | [x] | [x] | [x] | [x] |
| academic_registration | plan_classes, draft_registration | [x] | [x] | [x] | [x] | [x] |
| personal_calendar | read_schedule, find_free_slots, reminder_channels, export_ics, draft_calendar_change, draft_google_copy | [x] | [x] | [x] | [x] | [x] |
| custom_skills | list_user_skills | [x] | [x] | [x] | [x] | [x] |
| document_reader | ocr_image | [x] | [x] | [x] | [x] | [x] |
| study_projects | list_projects, get_project, list_project_documents, search_project_documents | [x] | [x] | [x] | [x] | [x] |
| connections | (không có: chỉ thẻ chat) | [x] | [x] | [x] | [x] | [x] |
| student_workflows | (không có: chỉ thẻ chat) | [x] | [x] | [x] | [x] | [x] |
| student_qa | search_regulations, get_source_document | [x] | [x] | [x] | [x] | [x] |
| student_requests | list_request_templates (mail không thành tool) | [x] | [x] | [x] | [x] | [x] |
| (lõi) | ping, school_week, list_skills, read_memory | [x] | [x] | — | — | — |

## Hạng mục chung

- [x] Bước 1–3: kiểm kê, kiến trúc folder-per-tool, chuẩn tool (mã lỗi, timeout, retry, circuit breaker, giới hạn, log JSON, `ping`)
- [x] Bước 4a–4f: 37 tool; logic thuần sang `mcp_servers/services/`
- [x] R6: công tắc «Cho agent ngoài gọi» theo server cũ (D6)
- [x] Bước 4g: `scripts/` của mọi skill sang `app/skill_runtime/<skill>/` (D9; 13 commit, mỗi skill cả bộ test)
- [x] Bước 5: `mcp_servers/scripts/build_skill_map.py` → `SKILL_TOOL_MAP.md` / `.json`; `scripts/lint_skills.py` (0 lỗi); lời dẫn sinh từ manifest (`instructions` của `initialize`)
- [x] Bước 6: viết lại mọi `SKILL.md` (mục «MCP server `mcp_servers`» ở đầu thân, D15–D16)
- [x] Bước 7: snapshot `tools/list` (`mcp_servers/tests/test_contract.py`), E2E mọi tool qua MCP (`tests/core/test_mcp_server_e2e.py`: 37 tool × thành công + lỗi có chủ đích), app tắt → `UPSTREAM_ERROR`
- [x] Transport stdio (D2; `mcp_servers/tests/test_stdio.py`, có chạy tiến trình thật)
- [x] Bước 8: README bàn giao (`mcp_servers/README.md`), DECISIONS, RISKS, BLOCKERS
- [x] Kiểm tra cuối: cả bộ test, `lint_skills.py`, `ping`, `/healthz`, `/readyz` (server thật ở 8001, rồi tắt)
- [x] 4h: vòng agent gọi `mcp__mcp_servers__<tool>`, tool đọc thuần qua 8001 với khóa của app, vỏ desktop mở/tắt server (D21–D24); eval trả phí (chủ dự án cho phép 2026-12-16): lần 1 (`evals/agent/runs/main_path_20261216_4h_mcp_servers.json`, cả hai phần) chọn đúng skill 313/350 trên đường agent (trước 4h `…_parallel.json`: 318), hỏi đáp quy chế đường agent 61/82 rule_pass (trước: 59), recall nguồn 0,7125 (0,7235), 82/82 model trả lời; 6 câu đổi sai, phần lớn do mô tả `tool.yaml` viết cho agent ngoài («Dùng khi … D9 ở đâu» kéo câu sang `find_place`, `get_program`, `classes_on`). Sửa: tool chỉ có ở server giữ mô tả, schema và thứ tự cũ, prompt chỉ khác tên (đã so golden). Lần 2 chỉ phần chọn skill (`…_20261217_4h_old_descriptions.json`): 314/350, đường cũ 314; khác trước 4h 6/350 câu, trong mức nhiễu (hai lần chạy gần nhau của cùng bản lệch 5/138). Trang MCP đọc server mới và gỡ tab cũ: hoãn (D24)

## Việc tiếp theo

Đợt chuyển xong; đợt 2 (dưới) đã làm trang MCP đọc server mới và gỡ 13 server cũ. Script cũ không bị xóa: mọi tệp của `skills/<skill>/scripts/` nằm ở
`app/skill_runtime/<skill>/` và vẫn chạy (D9, D17); không có `_deprecated/`.

## Đợt 2 (2026-12-17): trang MCP đọc server mới, gỡ tab MCP và 13 server cũ

Nền trước đợt: 3417 test qua, 1 hỏng (`test_corpus_moved_links`, của phiên khác: D27); `lint_skills.py` 0 lỗi.

- [x] A. Tài liệu: B4 (timetable-lookup: `skill_view` 8840 → 7246 ký tự, chi tiết «Action và tool» chuyển nguyên văn
  sang `skills/timetable_lookup/references/action_va_tool.md`); luật mới của `lint_skills.py`: phần `skill_view` trả
  phải dưới 8000 ký tự (D26; cả 13 skill qua, lớn nhất personal-calendar 7838); B1 (nút `.ics` chỉ có trên giao diện
  web, client MCP dùng `export_ics`); `test_corpus_moved_links` hỏng độc lập (D27)
- [x] B. Mô tả tool của vòng agent chuyển vào `tool.yaml` (khối `agent_prompt`: mô tả, inputSchema, thứ tự của
  31 tool đọc của server cũ; D28); `mcp_tools._build` không còn đọc server cũ. Prompt giống golden từng byte, cả khi
  không còn server cũ nào (`test_main_path_prompt_golden_needs_no_old_builtin_server`, so `bytes`); R15 đóng, không cần eval
- [x] C. Trang MCP đọc server mới: `GET /v1/mcp/server` (`app/core/mcp/server_page.py`: 37 tool từ `tool.yaml`,
  trạng thái từ `/readyz` của 8001, nhóm theo công tắc), `PUT /v1/mcp/server/switches/<nhóm>`; trang hiện
  `McpServerPanel.tsx` (đang chạy/chưa chạy, tool bị loại, tool theo nhóm với công tắc, lệnh kết nối). Test:
  `tests/core/test_mcp_server_page.py` (7), `McpServerPanel.test.tsx` (4), `McpPage.test.tsx` (+1); E2E
  `tests/core/test_mcp_server_e2e.py` qua; golden tập route thêm hai route (có chủ đích)
- [x] D. Tag `pre-remove-old-servers` (= `861dcac`). Gỡ 13 thư mục server cũ, dấu `builtin`, `scripts/sync_mcp_tools.py`,
  mục «Tool MCP» trỏ server cũ trong 9 `SKILL.md`, nhánh «có sẵn» của trang MCP (D30). Công tắc thành nhóm trong
  `mcp_servers/switches.yaml` (cùng giá trị, D29); tool lập nháp gửi tới `POST /v1/mcp/server/drafts`, vẫn chờ «Cho phép
  một lần». Tài liệu (`README.md`, `docs/mcp_servers.md`, `docs/mcp_plan.md`, `docs/mcp_server_plan.md`) và chú thích
  đã đổi; grep không còn tham chiếu mồ côi (còn lại là lịch sử: DECISIONS, PROGRESS, bảng tiến độ). Kết quả: pytest
  3447 qua, 1 hỏng (`test_corpus_moved_links`, D27); `lint_skills.py` 13 skill, 37 tool, 0 lỗi; vitest 33 tệp, 189 test
  qua; `tsc` sạch; E2E `tests/core/test_mcp_server_e2e.py` qua; vòng agent mẫu
  (`test_a_sample_turn_calls_a_tool_of_mcp_servers_by_its_mcp_name`: lượt chat gọi `mcp__system__school_week`
  qua `server_link`, rồi `finish`) qua; prompt vòng agent giống golden từng byte

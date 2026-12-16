# Tiến độ chuyển skill sang MCP server `mcp_servers`

Kế hoạch: [docs/mcp_server_plan.md](../docs/mcp_server_plan.md). Quyết định tự chọn: [DECISIONS.md](DECISIONS.md).
Rủi ro, bug: [RISKS.md](RISKS.md). Bị chặn: [BLOCKERS.md](BLOCKERS.md).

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
- [!] 4h: bị chặn (BLOCKERS.md K1), cần chủ dự án cho chạy eval trả phí

## Việc tiếp theo

Chỉ còn 4h (bị chặn, BLOCKERS.md K1). Script cũ không bị xóa: mọi tệp của `skills/<skill>/scripts/` nằm ở
`app/skill_runtime/<skill>/` và vẫn chạy (D9, D17); không có `_deprecated/`.

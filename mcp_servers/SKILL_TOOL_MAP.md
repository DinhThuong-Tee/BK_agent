# Bản đồ skill ↔ tool của server `mcp_servers`

Sinh bằng `python -X utf8 -m mcp_servers.scripts.build_skill_map` từ `tools/*/tool.yaml` (trường `skills`) và
bảng các bước trong `skills/*/SKILL.md`; không sửa tay. `scripts/lint_skills.py` kiểm hai nguồn khớp nhau.

## Theo skill

| Skill | Tool riêng | Tool chung dùng trong các bước |
|---|---|---|
| `academic-progress` (Tiến độ học tập) | `estimate_progress`, `get_gpa`, `get_marks`, `get_program` | — |
| `academic-registration` (Đăng ký học HUST) | `draft_registration`, `plan_classes` | — |
| `connections` (Kết nối dịch vụ) | — | `ping` |
| `custom-skills` (Quản lý skill mở rộng) | `list_user_skills` | `list_skills` |
| `document-reader` (Đọc ảnh và tài liệu) | `ocr_image` | — |
| `personal-calendar` (Lịch cá nhân) | `draft_calendar_change`, `draft_google_copy`, `export_ics`, `find_free_slots`, `read_schedule`, `reminder_channels` | — |
| `student-qa` (Hỏi đáp sinh viên) | `get_source_document`, `search_regulations` | — |
| `student-requests` (Soạn đơn và email) | `list_request_templates` | — |
| `student-workflows` (Tác vụ sinh viên) | — | `read_memory`, `school_week`, `list_skills` |
| `study-profile` (Hồ sơ học tập cá nhân) | `check_registration`, `read_graph`, `upcoming_deadlines` | — |
| `study-projects` (Dự án học tập) | `get_project`, `list_project_documents`, `list_projects`, `search_project_documents` | — |
| `timetable-lookup` (Tra cứu thời khóa biểu) | `classes_on`, `compare_timetable`, `draft_portal_timetable_calendar`, `draft_portal_timetable_refresh`, `read_portal_timetable`, `read_timetable` | `school_week` |
| `wayfinding` (Chỉ đường) | `find_place`, `get_directions`, `next_class` | — |

## Theo tool

| Tool | Skill | Chạy | Duyệt | Công tắc | Tham số (bắt buộc in đậm) |
|---|---|---|---|---|---|
| `mcp__mcp_servers__check_registration` | study-profile | local | none | study_profile | **course_codes**, semester |
| `mcp__mcp_servers__classes_on` | timetable-lookup | local | none | timetable_lookup | when |
| `mcp__mcp_servers__compare_timetable` | timetable-lookup | local | none | timetable_lookup | semester |
| `mcp__mcp_servers__draft_calendar_change` | personal-calendar | app | draft | personal_calendar | all_matches, calendar_provider, delete_series, events, from_day, **operation**, query, target_index, to_day |
| `mcp__mcp_servers__draft_google_copy` | personal-calendar | app | draft | personal_calendar | query |
| `mcp__mcp_servers__draft_portal_timetable_calendar` | timetable-lookup | app | draft | timetable_lookup | codes |
| `mcp__mcp_servers__draft_portal_timetable_refresh` | timetable-lookup | app | draft | timetable_lookup | — |
| `mcp__mcp_servers__draft_registration` | academic-registration | app | draft | academic_registration | items, kind, operation, semester |
| `mcp__mcp_servers__estimate_progress` | academic-progress | local | none | academic_progress | — |
| `mcp__mcp_servers__export_ics` | personal-calendar | app | none | personal_calendar | — |
| `mcp__mcp_servers__find_free_slots` | personal-calendar | app | none | personal_calendar | **duration_minutes**, **from_day**, scope, **to_day**, weekdays, window_end, window_start |
| `mcp__mcp_servers__find_place` | wayfinding | local | none | wayfinding | **text** |
| `mcp__mcp_servers__get_directions` | wayfinding | local | none | wayfinding | **destination**, origin |
| `mcp__mcp_servers__get_gpa` | academic-progress | app | none | academic_progress | — |
| `mcp__mcp_servers__get_marks` | academic-progress | app | none | academic_progress | — |
| `mcp__mcp_servers__get_program` | academic-progress | app | none | academic_progress | — |
| `mcp__mcp_servers__get_project` | study-projects | app | none | study_projects | **project_id** |
| `mcp__mcp_servers__get_source_document` | student-qa | app | none | student_qa | passage, **source** |
| `mcp__mcp_servers__list_project_documents` | study-projects | app | none | study_projects | **project_id** |
| `mcp__mcp_servers__list_projects` | study-projects | app | none | study_projects | — |
| `mcp__mcp_servers__list_request_templates` | student-requests | app | none | student_requests | — |
| `mcp__mcp_servers__list_skills` | Chung | app | none | bk_agent | — |
| `mcp__mcp_servers__list_user_skills` | custom-skills | app | none | custom_skills | — |
| `mcp__mcp_servers__next_class` | wayfinding | local | none | wayfinding | — |
| `mcp__mcp_servers__ocr_image` | document-reader | local | none | document_reader | **image_base64** |
| `mcp__mcp_servers__ping` | Chung | local | none | — | — |
| `mcp__mcp_servers__plan_classes` | academic-registration | local | none | academic_registration | cohort, **course_codes**, semester, wishes |
| `mcp__mcp_servers__read_graph` | study-profile | local | none | study_profile | query |
| `mcp__mcp_servers__read_memory` | Chung | app | none | bk_memory | — |
| `mcp__mcp_servers__read_portal_timetable` | timetable-lookup | app | none | timetable_lookup | — |
| `mcp__mcp_servers__read_schedule` | personal-calendar | app | none | personal_calendar | **from_day**, scope, **to_day** |
| `mcp__mcp_servers__read_timetable` | timetable-lookup | local | none | timetable_lookup | **query** |
| `mcp__mcp_servers__reminder_channels` | personal-calendar | app | none | personal_calendar | — |
| `mcp__mcp_servers__school_week` | Chung | local | none | bk_agent | day |
| `mcp__mcp_servers__search_project_documents` | study-projects | app | none | study_projects | limit, **project_id**, **question** |
| `mcp__mcp_servers__search_regulations` | student-qa | app | none | student_qa | **query** |
| `mcp__mcp_servers__upcoming_deadlines` | study-profile | local | none | study_profile | — |

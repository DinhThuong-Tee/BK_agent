# Bản đồ skill ↔ tool của server `mcp_servers`

Sinh bằng `python -X utf8 -m mcp_servers.scripts.build_skill_map` từ `tools/<server con>/*/tool.yaml` (trường
`skills`; thư mục cha là server con, tên tool `mcp__<server con>__<tool>`) và
bảng các bước trong `skills/*/SKILL.md`; không sửa tay. `scripts/lint_skills.py` kiểm hai nguồn khớp nhau.

## Theo skill

| Skill | Tool riêng | Tool chung dùng trong các bước |
|---|---|---|
| `academic-progress` (Tiến độ học tập) | `estimate_progress`, `get_gpa`, `get_marks`, `get_program` | — |
| `academic-registration` (Đăng ký học HUST) | `draft_registration`, `plan_classes` | — |
| `connections` (Kết nối dịch vụ) | — | `ping` |
| `custom-skills` (Quản lý skill mở rộng) | `list_user_skills` | `list_skills` |
| `document-reader` (Đọc ảnh và tài liệu) | `ocr_image` | — |
| `exam-planning` (Kế hoạch ôn thi) | `draft_calendar_change`, `find_free_slots`, `read_graph`, `read_schedule` | — |
| `personal-calendar` (Lịch cá nhân) | `draft_calendar_change`, `draft_google_copy`, `export_ics`, `find_free_slots`, `read_schedule`, `reminder_channels` | — |
| `student-qa` (Hỏi đáp sinh viên) | `get_source_document`, `search_regulations` | — |
| `student-requests` (Soạn đơn và email) | `list_request_templates` | — |
| `student-workflows` (Tác vụ sinh viên) | — | `read_memory`, `school_week`, `list_skills` |
| `study-plan` (Lập kế hoạch học tập) | `draft_calendar_change`, `find_free_slots`, `read_graph`, `read_schedule` | — |
| `study-profile` (Hồ sơ học tập cá nhân) | `check_registration`, `read_graph`, `upcoming_deadlines` | — |
| `study-projects` (Dự án học tập) | `get_project`, `list_project_documents`, `list_projects`, `search_project_documents` | — |
| `timetable-lookup` (Tra cứu thời khóa biểu) | `classes_on`, `compare_timetable`, `draft_portal_timetable_calendar`, `draft_portal_timetable_refresh`, `read_portal_timetable`, `read_timetable` | `school_week` |
| `wayfinding` (Chỉ đường) | `find_place`, `get_directions`, `next_class` | — |

## Theo tool

| Tool | Skill | Chạy | Duyệt | Server con | Tham số (bắt buộc in đậm) |
|---|---|---|---|---|---|
| `mcp__academic__estimate_progress` | academic-progress | local | none | academic | — |
| `mcp__academic__get_gpa` | academic-progress | app | none | academic | — |
| `mcp__academic__get_marks` | academic-progress | app | none | academic | — |
| `mcp__academic__get_program` | academic-progress | app | none | academic | — |
| `mcp__calendar__draft_calendar_change` | personal-calendar, exam-planning, study-plan | app | draft | calendar | all_matches, calendar_provider, delete_series, events, from_day, **operation**, query, target_index, to_day |
| `mcp__calendar__draft_google_copy` | personal-calendar | app | draft | calendar | query |
| `mcp__calendar__export_ics` | personal-calendar | app | none | calendar | — |
| `mcp__calendar__find_free_slots` | personal-calendar, exam-planning, study-plan | app | none | calendar | **duration_minutes**, **from_day**, max_minutes_per_day, scope, strategy, **to_day**, weekdays, window_end, window_start |
| `mcp__calendar__read_schedule` | personal-calendar, exam-planning, study-plan | app | none | calendar | **from_day**, scope, **to_day** |
| `mcp__calendar__reminder_channels` | personal-calendar | app | none | calendar | — |
| `mcp__campus__find_place` | wayfinding | local | none | campus | **text** |
| `mcp__campus__get_directions` | wayfinding | local | none | campus | **destination**, origin |
| `mcp__campus__next_class` | wayfinding | local | none | campus | — |
| `mcp__documents__get_project` | study-projects | app | none | documents | **project_id** |
| `mcp__documents__get_source_document` | student-qa | app | none | documents | passage, **source** |
| `mcp__documents__list_project_documents` | study-projects | app | none | documents | **project_id** |
| `mcp__documents__list_projects` | study-projects | app | none | documents | — |
| `mcp__documents__list_request_templates` | student-requests | app | none | documents | — |
| `mcp__documents__ocr_image` | document-reader | local | none | documents | **image_base64** |
| `mcp__documents__search_project_documents` | study-projects | app | none | documents | limit, **project_id**, **question** |
| `mcp__documents__search_regulations` | student-qa | app | none | documents | **query** |
| `mcp__files__draft_file_changes` | Chung | local | draft | files | **changes**, **summary** |
| `mcp__files__edit_file_copy` | Chung | local | draft | files | cells, content, edits, **path**, **summary** |
| `mcp__files__list_files` | Chung | local | none | files | deep, folder |
| `mcp__files__read_file` | Chung | local | none | files | **path**, start_line |
| `mcp__files__search_files` | Chung | local | none | files | folder, **text** |
| `mcp__profile__check_registration` | study-profile | local | none | profile | **course_codes**, semester |
| `mcp__profile__read_graph` | study-profile, exam-planning, study-plan | local | none | profile | query |
| `mcp__profile__read_memory` | Chung | app | none | profile | — |
| `mcp__profile__upcoming_deadlines` | study-profile | local | none | profile | — |
| `mcp__system__list_skills` | Chung | app | none | system | — |
| `mcp__system__list_user_skills` | custom-skills | app | none | system | — |
| `mcp__system__ping` | Chung | local | none | system | — |
| `mcp__system__school_week` | Chung | local | none | system | day |
| `mcp__timetable__classes_on` | timetable-lookup | local | none | timetable | when |
| `mcp__timetable__compare_timetable` | timetable-lookup | local | none | timetable | semester |
| `mcp__timetable__draft_portal_timetable_calendar` | timetable-lookup | app | draft | timetable | codes |
| `mcp__timetable__draft_portal_timetable_refresh` | timetable-lookup | app | draft | timetable | — |
| `mcp__timetable__draft_registration` | academic-registration | app | draft | timetable | items, kind, operation, semester |
| `mcp__timetable__plan_classes` | academic-registration | local | none | timetable | cohort, **course_codes**, fixed_classes, list_classes, semester, wishes |
| `mcp__timetable__read_portal_timetable` | timetable-lookup | app | none | timetable | — |
| `mcp__timetable__read_timetable` | timetable-lookup | local | none | timetable | **query** |

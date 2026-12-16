# Rủi ro và bug phát hiện khi chuyển

Bug phát hiện được ghi ở đây, không tự sửa logic (giữ hành vi nghiệp vụ).

| # | Loại | Nội dung | Trạng thái |
|---|---|---|---|
| B1 | Bug có sẵn | `classes_on` với «xuất» trả lời nhắc nút tải `.ics`, nút này không có khi gọi qua MCP (`saved_days.export_answer`) | Giữ nguyên; client MCP dùng `export_ics` |
| B2 | Test chập chờn | `tests/skill_system/test_skill_scripts.py::test_a_script_blocked_in_a_host_call_is_killed` (thời gian) và `test_enabled_catalogue_is_cached_until_the_skills_change` (mtime): đôi khi hỏng khi chạy cả bộ, chạy riêng thì qua | Không liên quan đợt chuyển |
| B3 | Test hỏng do phiên khác | `tests/corpus/test_corpus_moved_links.py` hỏng vì thay đổi chưa commit của một phiên khác trong `config/moved_links.json` | Không phải của đợt này |
| R1 | Vận hành | Tool `runs: app` chỉ chạy khi app chạy ở 8000; `ping`/`/readyz` báo `app_upstream` | Đã có |
| R2 | Hành vi | Qua MCP mỗi lời gọi `find_free_slots` có `scratch` riêng: `slot_id` không dùng lại được; mô tả bảo dùng ngày giờ đã chọn | Đã ghi trong mô tả tool |
| R3 | Hiệu năng | Một bước loopback cho tool `runs: app` (vài ms) | Chấp nhận |
| R5 | Bảo trì | Hai giao thức MCP song song (tab MCP cũ của app và server mới) cho tới bước 4h | Mở (BLOCKERS.md) |
| R6 | Dữ liệu cá nhân | Tool đọc của server mới trả dữ liệu cá nhân cho mọi client ở 127.0.0.1:8001 | Đóng bằng D6 (công tắc theo server cũ) |
| R7 | Giới hạn | `SKILL.md` của personal_calendar gần trần `SKILL_VIEW_LIMIT` 8000 ký tự của `skill_view`; viết thêm phải rút chữ khác | Theo dõi (test `test_agent_skill_view.py`) |
| R8 | Hành vi | Schema của tool mới chặt hơn tool MCP cũ (khóa lạ trong `events`, giờ `HH:MM`, `project_id` chỉ chữ/số/gạch) | Có ý; test so với model Pydantic cũ cho ca hợp lệ |

# Rủi ro và bug phát hiện khi chuyển

Bug phát hiện được ghi ở đây, không tự sửa logic (giữ hành vi nghiệp vụ).

| # | Loại | Nội dung | Trạng thái |
|---|---|---|---|
| B1 | Bug có sẵn | `classes_on` với «xuất» trả lời nhắc nút tải `.ics`, nút này không có khi gọi qua MCP (`saved_days.export_answer`) | Code giữ nguyên (không đổi logic). Đợt 2: `SKILL.md` của timetable_lookup ghi nút chỉ có trên giao diện web, client MCP dùng `export_ics` (bảng các bước và bước 5) |
| B2 | Test chập chờn | `tests/skill_system/test_skill_scripts.py::test_a_script_blocked_in_a_host_call_is_killed` (thời gian) và `test_enabled_catalogue_is_cached_until_the_skills_change` (mtime): đôi khi hỏng khi chạy cả bộ, chạy riêng thì qua | Không liên quan đợt chuyển |
| B3 | Test hỏng do phiên khác | `tests/corpus/test_corpus_moved_links.py` hỏng vì thay đổi chưa commit của một phiên khác trong `config/moved_links.json` | Không phải của đợt này |
| R1 | Vận hành | Tool `runs: app` chỉ chạy khi app chạy ở 8000; `ping`/`/readyz` báo `app_upstream` | Đã có |
| R2 | Hành vi | Qua MCP mỗi lời gọi `find_free_slots` có `scratch` riêng: `slot_id` không dùng lại được; mô tả bảo dùng ngày giờ đã chọn | Đã ghi trong mô tả tool |
| R3 | Hiệu năng | Một bước loopback cho tool `runs: app` (vài ms) | Chấp nhận |
| R5 | Bảo trì | Hai giao thức MCP song song (tab MCP cũ của app và server mới); vòng agent chỉ dùng server mới từ bước 4h | Đóng (đợt 2, D30): 13 server cũ đã gỡ; tab MCP chỉ còn phục vụ server sinh viên tạo và server ngoài app |
| R6 | Dữ liệu cá nhân | Tool đọc của server mới trả dữ liệu cá nhân cho mọi client ở 127.0.0.1:8001 | Đóng: D6 (công tắc), rồi D32 (agent ngoài không bao giờ nhận dữ liệu của chủ, kể cả khi bật công tắc) |
| R7 | Giới hạn | `SKILL.md` của personal_calendar gần trần `SKILL_VIEW_LIMIT` 8000 ký tự của `skill_view`; viết thêm phải rút chữ khác | Sau bước 6: 7961 ký tự (test `test_agent_skill_view.py` giữ `truncated: false`) |
| R8 | Hành vi | Schema của tool mới chặt hơn tool MCP cũ (khóa lạ trong `events`, giờ `HH:MM`, `project_id` chỉ chữ/số/gạch) | Có ý; test so với model Pydantic cũ cho ca hợp lệ |
| B4 | Bug có sẵn | Thân `SKILL.md` của timetable_lookup dài hơn `SKILL_VIEW_LIMIT`: `skill_view` cắt phần cuối | Đóng (đợt 2): 8840 → 7246 ký tự; chi tiết «Action và tool» (đối chiếu, nháp sửa theo file, hook `turn_notices`, route từ khóa) chuyển nguyên văn sang `references/action_va_tool.md`, `SKILL.md` trỏ tới; `lint_skills.py` chặn tái phát (D26) |
| R9 | Hành vi vòng agent | Thân `SKILL.md` có thêm mục cho client MCP; vòng agent của app đọc nó qua `skill_view` nhưng không có tool `mcp__mcp_servers__*` | Câu mở đầu của mục nói rõ (D15); tên tool không có trong danh mục thì vòng agent không gọi được |
| R10 | Phiên khác | Phiên đang sửa `calendar_turns.py` / `test_telegram_calendar.py` (chưa commit) sẽ thấy tệp ở `app/skill_runtime/personal_calendar/` thay vì `skills/personal_calendar/scripts/` | Thay đổi của họ giữ nguyên trong tệp ở chỗ mới (D19) |
| R11 | Đường dẫn trong tài liệu lịch sử | `docs/archive/`, nhật ký `docs/bk_agent_progress.md`, `evals/` và `notes/` vẫn ghi `skills/<skill>/scripts/` | Có ý: lịch sử không viết lại |
| R12 | Vận hành | Chỉ chạy `uvicorn app.main:app` (không qua vỏ desktop) thì không ai mở 8001: tool đọc chạy trên server báo «chưa chạy» cho model (ToolRetry), lượt không hỏng. Mở tay server cần cùng `MCP_APP_KEY` ở hai tiến trình, không thì app bị coi là client ngoài | Chấp nhận (D23); ghi ở `desktop/CLAUDE.md` |
| R13 | Hành vi vòng agent | Quan sát của tool đọc chạy trên server có thêm khóa `text` (server luôn trả `text`); các khóa cũ và `render` giữ nguyên | Chấp nhận: eval 4h trong mức nhiễu (PROGRESS.md) |
| R14 | Vận hành | Tool đọc qua 8001 thêm một bước HTTP loopback; tool `runs: app` (`read_portal_timetable`, `list_user_skills`) đi app → 8001 → app | Chấp nhận (R3) |
| R15 | Bảo trì | Mô tả tool trong prompt của vòng agent còn đọc từ server cũ (D25): gỡ server cũ mà không chuyển mô tả thì prompt đổi | Đóng (đợt 2, D28): mô tả ở `agent_prompt` của `tool.yaml`; prompt giống golden từng byte cả khi không có server cũ; không cần chạy lại eval |
| R16 | Client ngoài | Client đã nối tới `/mcp/<server cũ>` (ví dụ `claude mcp add … /mcp/academic_progress`) mất kết nối; resource `SKILL.md` qua MCP và prompt `/hoi` của server `student_qa` cũ không còn | Có ý (D30): nối lại `http://127.0.0.1:8001/mcp`; tài liệu đã đổi lệnh kết nối. Server mới chưa có resource/prompt |
| R17 | Vận hành | `mcp_servers/switches.yaml` được trang MCP ghi; tệp sửa tay sai cú pháp làm registry loại mọi tool có `switch:` (chỉ còn `ping`) | `/readyz` và trang MCP liệt kê tool bị loại kèm lý do; test dùng bản sao |
| R18 | Phiên khác | `web/src/mcp/McpPage.tsx` có thay đổi chưa commit của phiên khác (shimmer); commit đợt 2 D chỉ chứa bản HEAD cộng phần gỡ nhánh «có sẵn», thay đổi kia để nguyên trong tệp | Không đụng |
| R19 | Dữ liệu cá nhân | D32 chỉ chặn đường MCP. Chương trình chạy trên chính máy này với quyền của người dùng vẫn đọc được tệp trong `data/` | Chấp nhận: app một người dùng, chỉ nghe trên máy này. Từ 2026-12-30 API của app đòi mã phiên khi mở bằng cửa sổ (`app/core/entry.py`, C4), nên gọi thẳng cổng của app không đọc được nữa. Cần xem lại trước khi mở app hay server ra mạng |
| R20 | Vận hành | Cửa sổ khách (D33) mở trên máy chạy BK-Agent: agent ở máy khác muốn dùng thì máy đó phải chạy BK-Agent. Mỗi lần đọc phải đăng nhập lại; client bỏ cuộc giữa chừng thì cửa sổ vẫn mở tới hết 130 giây và kết quả bị bỏ | Lời gọi lâu được trả bằng luồng sự kiện để client không bỏ cuộc sau 60 giây (`server.py` `_answered`); chưa giữ phiên giữa các lần đọc |
| R21 | Chi phí | `search_regulations` là `shared`: agent ngoài gọi nhiều có thể dùng model trả phí của chủ (GraphRAG) | Chủ dự án tắt được bằng công tắc của `documents` (đang tắt) |
| R22 | Tài liệu | Bảng tool trong `SKILL.md` viết cho mọi client MCP, còn ghi cả tool nhóm `owner` | Agent ngoài đọc `tools/list` và `instructions` của server, đã đúng theo nhóm; sửa `SKILL.md` đổi chữ vòng agent đọc nên để tới đợt có eval |

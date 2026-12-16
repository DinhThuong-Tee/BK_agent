# Quyết định của đợt chuyển skill sang MCP server

Quyết định của chủ dự án (S1–S10) ghi ở [docs/mcp_server_plan.md](../docs/mcp_server_plan.md). Tệp này ghi các quyết
định Claude tự chọn khi chạy tự chủ theo mục tiêu ngày 2026-12-16 («chế độ tự chủ»: điểm mơ hồ thì chọn phương án an
toàn nhất, ghi lý do). Mặc định của mục tiêu chỉ áp cho điểm còn mơ hồ; điểm chủ dự án đã chốt thì giữ.

| # | Điểm | Chọn | Lý do |
|---|---|---|---|
| D1 | Tên server | `mcp_servers` (không lấy tên thư mục dự án `bk_agent`) | Chủ dự án đã chốt (S2); tên `bk_agent` đang là một server cũ của tab MCP |
| D2 | Transport | HTTP `POST /mcp` ở 127.0.0.1:8001 (chính) và thêm stdio (`python -m mcp_servers.server --stdio`) | Chủ dự án chốt tiến trình riêng, cổng 8001 (S4); mục tiêu mặc định stdio, nên có cả hai, cùng một executor. `/healthz`, `/readyz`, `/metrics` chỉ có ở HTTP |
| D3 | Stack | Giao thức JSON-RPC tự viết, pydantic v2, jsonschema, PyYAML, pytest; không FastMCP | Chủ dự án chốt «giữ bản tự viết» (S3) và «không agent framework trong runtime» |
| D4 | Client | Claude Code (`mcp__mcp_servers__<tool>`) và vòng agent của app | S5 |
| D5 | Ít tool | 37 tool, mỗi tool một việc; giữ đúng danh sách tool MCP cũ (36 + `ping`) | Không thêm tool ngoài danh sách đã duyệt; S7 hoãn tool nháp mới |
| D6 | R6: dữ liệu cá nhân qua cổng 8001 | Mỗi tool ghi `switch: <server cũ>`; executor từ chối (PERMISSION_DENIED, trước handler) khi server đó chưa bật «Cho agent ngoài gọi» (đọc `mcp_servers/<server>/server.yaml` mỗi lần gọi). Chỉ `ping` không có | An toàn nhất và đúng quyết định của chủ dự án 2026-12-11 (mặc định tắt cho server có dữ liệu cá nhân): server mới không lộ hơn endpoint MCP cũ của app |
| D7 | Chạy trong server hay chuyển về app | Tool chỉ đọc tệp/SQLite riêng thì chạy trong server; tool cần cửa sổ Chrome, phiên Google/Telegram, chỉ mục trong RAM, hoặc lúc đọc cũng ghi DB của app (`list_user_skills`, `search_project_documents`, `list_skills`) thì chuyển về app | Một tiến trình ghi mỗi DB; không chép bí mật sang tiến trình khác |
| D8 | Frontmatter `SKILL.md` | Không thêm `mcp_server` / `mcp_tools` vào frontmatter; bảng tool nằm ở thân (mục «MCP server `mcp_servers`»), `lint_skills.py` đọc thân | Sửa frontmatter là đổi golden prompt ý định, chỉ được làm sau eval trả phí đã duyệt (skills/CLAUDE.md) |
| D9 | `scripts/` của skill | Chuyển nguyên sang `app/skill_runtime/<skill>/` (code app còn chạy: mixin, route, worker, mail, sandbox), không xóa, không đổi hành vi | Mục tiêu cấm xóa; code này không «cũ» mà đang chạy, nên không vào `_deprecated/`. Tệp đã deprecated (`api_tools.py` các skill) vẫn phục vụ route `/v1/tools` mà tool `runs: app` gọi, nên đi cùng |
| D10 | Vòng agent của app gọi 8001 (bước 4h) | Chưa làm, ghi ở BLOCKERS.md | Đổi tên tool đổi golden agent prompt, cần eval trả phí (S6: hỏi trước lúc chạy lệnh trả phí) |
| D11 | E2E | Client MCP thật bằng HTTP tới server (TestClient của `create_app`) với app thật trong tiến trình; mỗi tool một lần thành công và một lần lỗi có chủ đích | Không chạy MCP Inspector (tải gói npm) và không gọi app thật của chủ dự án ở 8000 (dữ liệu thật, cửa sổ Chrome) |
| D12 | Nơi để tệp theo dõi | `mcp_servers/` (PROGRESS, DECISIONS, RISKS, BLOCKERS, SKILL_TOOL_MAP) | Cạnh README của server; không làm rối gốc repo |
| D13 | Trang Skills sau 4g | Thư mục skill chỉ còn `SKILL.md`, `references/` (và `CLAUDE.md` của student_qa); trang Skills và «Tải về» hiện đúng thư mục đó, không kéo code từ `app/skill_runtime/` | Giữ quy tắc của chủ dự án 2026-12-11 («hiện mọi tệp của thư mục»); chỉ thư mục đổi |
| D14 | Lớp «lời dẫn sinh tự động» | `instructions` của `initialize` (sinh từ manifest) và `SKILL_TOOL_MAP.md` / `.json` (sinh bằng `mcp_servers/scripts/build_skill_map.py`); bảng trong `SKILL.md` viết tay, `scripts/lint_skills.py` kiểm khớp | Không sinh chữ vào `SKILL.md`: chữ cho agent đọc do người viết, và giữ dưới `SKILL_VIEW_LIMIT` |
| D15 | Chỗ đặt mục mới trong `SKILL.md` | Mục «MCP server `mcp_servers`» là mục đầu của thân; câu mở đầu ghi vòng agent của app không có các tool này mà dùng mục «Action và tool» | `skill_view` cắt ở 8000 ký tự; mục ở đầu không bị cắt; vòng agent của app giữ hành vi cũ |
| D16 | Rút gọn `SKILL.md` | Mục «Code» thành một đoạn trỏ tới `app/skill_runtime/<skill>/` và `mcp_servers/services/<skill>/`; mục «Tool MCP» cũ chỉ còn tên tool (test vẫn đòi đủ tên) | Danh sách tệp không còn nằm trong thư mục skill; cần chỗ dưới trần 8000 ký tự |
| D17 | `_deprecated/` | Không tạo: không script nào bị bỏ; mọi tệp rời `skills/<skill>/scripts/` sang `app/skill_runtime/<skill>/` và vẫn chạy (D9). Danh sách ở báo cáo cuối và `git log --stat` | Mục tiêu chỉ cho dời script cũ, cấm xóa; dời vào `_deprecated/` sẽ làm app hỏng |
| D18 | Snapshot hợp đồng | `mcp_servers/tests/snapshots/tools_list.json`; đổi có chủ ý thì sinh lại bằng `UPDATE_SNAPSHOT=1` | Lộ ra mọi thay đổi tên, tham số, schema trong review |
| D19 | Tệp đang dở của phiên khác | `calendar_turns.py` và `tests/personal_calendar/test_telegram_calendar.py` có thay đổi chưa commit của một phiên khác: commit chỉ chứa bản HEAD đã đổi import và đường dẫn; thay đổi của phiên kia ở nguyên trong tệp, tại chỗ mới, chưa commit | Không commit thay đổi của người khác, không làm mất chúng |
| D20 | Cách kiểm «không còn lệnh chạy script cũ» | `lint_skills.py` báo `python … scripts/`, `skills/<skill>/scripts`, `skills.<skill>.scripts` ở mọi chỗ trừ bảng chuyển đổi, và mọi đường dẫn trong dấu `` ` `` phải tồn tại | Bảng chuyển đổi phải ghi tên script cũ; chỗ khác thì không |

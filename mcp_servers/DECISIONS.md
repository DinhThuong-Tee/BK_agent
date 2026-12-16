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

# Việc bị chặn

| # | Việc | Vì sao chặn | Cần gì từ chủ dự án |
|---|---|---|---|
| K1 | Bước 4h: vòng agent của app gọi tool qua server 8001 thay cho tên `mcp__<server cũ>__<tool>`; `bk_agent.py` mở/tắt tiến trình MCP; trang MCP đọc server mới; gỡ tab MCP cũ | Đổi tên tool đổi `tests/golden/agent_system_prompt.txt`; golden chỉ được sinh lại sau eval trả phí đã duyệt (S6, skills/CLAUDE.md) | Cho phép chạy eval trả phí (`scripts/eval_agent_main_path.py --with-model`, như R0) để sinh lại golden. Đến lúc đó vòng agent của app vẫn gọi code trong tiến trình như cũ; Claude Code dùng server mới |

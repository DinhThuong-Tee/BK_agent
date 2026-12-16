---
id: custom-skills
name: Quản lý skill mở rộng
description: |
  Liệt kê, bật/tắt, xóa và thêm gói skill tư vấn từ giao diện chat.
  Dùng khi:
  - liệt kê, bật, tắt, xóa hoặc tải lên gói skill của chính BK-Agent (trang Skills)
  - nhờ dùng một skill mở rộng đã cài, theo tên hoặc ID
  Không dùng khi:
  - nói về kỹ năng mềm, kỹ năng cứng, “skill” học tập hay câu lạc bộ kỹ năng → Hỏi đáp sinh viên
---

# Quản lý skill mở rộng

Liệt kê, bật/tắt, xóa và thêm gói skill tư vấn từ giao diện chat.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__list_user_skills` | — | Skill người dùng đã cài |
| 2 | `mcp__mcp_servers__list_skills` | — | Mọi skill có sẵn (tool chung) |

| error_code | Làm gì |
|---|---|
| `INVALID_INPUT` | Sửa theo `hint`, gọi lại một lần |
| `NOT_FOUND` | Báo không thấy, không đoán |
| `TIMEOUT` | Tool đọc: gọi lại một lần; tool nháp: không |
| `UPSTREAM_ERROR` | App (cổng 8000) chưa chạy: báo sinh viên |
| `PERMISSION_DENIED` | Làm theo `hint`, không tự làm thay |
| `INTERNAL` | Báo lỗi, không gọi lại |

| Script cũ | Tool mới |
|---|---|
| `skills/custom_skills/scripts/agent_tools.py` | `mcp__mcp_servers__list_user_skills` |
| `skills/custom_skills/scripts/skill_routes.py` | `mcp__mcp_servers__list_skills` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Route từ khóa liệt kê hoặc quản lý skill người dùng (ZIP trong `user_skills/`).
2. Skill người dùng sinh văn bản tư vấn; script của gói chỉ chạy khi sinh viên cho phép từng lần, trong sandbox
   WebAssembly (`script_runs.py`, `sandbox.py`).

## Action và tool

- Route từ khóa (thứ tự 20), chạy trước mô hình hiểu ý định
- Route từ khóa (thứ tự 40), chạy trước mô hình hiểu ý định
- Tool của vòng agent, chỉ có khi bật `AGENT_MAIN_PATH` (docs/agent_main_path_plan.md):
  - `mcp__custom_skills__list_user_skills`: id, tên, mô tả của skill mở rộng đang bật; không bật, tắt hay chạy skill;
  - `use_user_skill`: chạy một skill đang bật với nguyên lời sinh viên qua `execute_skills` (như bộ chọn cũ); script
    của gói chỉ chạy sau «Cho phép một lần». Lượt kết thúc bằng câu trả lời hoặc card của skill đó;
  - `open_skills`: mở thẻ Skills như route từ khóa (tải gói ZIP, bật, tắt, xóa); sinh viên tự bấm trên thẻ.

## Tool MCP

Tool MCP cũ của app (server `custom_skills`, `http://127.0.0.1:8000/mcp/custom_skills`), không chạy thẳng script: `mcp__custom_skills__list_user_skills`.

## Code

`app/skill_runtime/custom_skills/` (app); việc của từng tệp ghi ở docstring đầu tệp.

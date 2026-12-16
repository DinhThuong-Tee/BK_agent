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

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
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

Code đọc dùng lại được của skill này là tool MCP của server `custom_skills` (`mcp_servers/custom_skills/`, `http://127.0.0.1:8000/mcp/custom_skills`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__custom_skills__list_user_skills`: Liệt kê các skill mở rộng (skill ZIP của người dùng) đang bật: id, tên, mô tả.

## Code (`app/skill_runtime/custom_skills/`)

Server MCP `mcp_servers` (cổng 8001, `docs/mcp_server_plan.md` bước 4e) có `mcp__mcp_servers__list_user_skills`
(chuyển về app, cần app đang chạy). Vòng agent của app vẫn gọi tên cũ cho tới bước 4h.

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `routing.py`
- `sandbox.py`
- `script_runs.py`
- `skill.py`
- `skill_package.py`
- `skill_router.py`
- `skill_routes.py`
- `skills.py`

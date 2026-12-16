---
id: study-projects
name: Dự án học tập
description: |
  Tổ chức không gian dự án, tài liệu và hỏi đáp trong ngữ cảnh từng dự án.
  Dùng khi:
  - tạo, xem danh sách, mở hoặc xóa dự án học tập (đồ án, môn học, nhóm)
  - hỏi trong chat của một dự án về tài liệu đã tải lên dự án đó
  Không dùng khi:
  - hỏi quy chế của Trường ngoài một dự án → Hỏi đáp sinh viên
  - lập kế hoạch học tập cá nhân dựa trên lịch → Tác vụ sinh viên
---

# Dự án học tập

Tổ chức không gian dự án, tài liệu và hỏi đáp trong ngữ cảnh từng dự án.

## MCP server `mcp_servers`

Client MCP (Claude Code) dùng tool của server `mcp_servers` (`http://127.0.0.1:8001/mcp` hoặc `--stdio`), không chạy script. Gọi `mcp__mcp_servers__ping` trước; lỗi hay thiếu tool thì báo server chưa chạy, không làm thay. Vòng agent của app không có các tool này: nó dùng mục «Action và tool».

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__mcp_servers__list_projects` | — | Các dự án học tập |
| 2 | `mcp__mcp_servers__get_project` | `project_id` | Một dự án |
| 3 | `mcp__mcp_servers__list_project_documents` | `project_id` | Tài liệu của dự án |
| 4 | `mcp__mcp_servers__search_project_documents` | `project_id`, `question`, `limit` | Tìm đoạn trong tài liệu |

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
| `skills/study_projects/scripts/project_routes.py` | `mcp__mcp_servers__list_projects`, `mcp__mcp_servers__get_project`, `mcp__mcp_servers__list_project_documents` |
| `skills/study_projects/scripts/api_tools.py` | `mcp__mcp_servers__search_project_documents` |

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill.
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Route từ khóa nhận tin nhắn về dự án học tập.
2. Trả lời dựa trên tài liệu của dự án đó.

## Action và tool

- Route từ khóa (thứ tự 30), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/study_projects/agent_tools.py`): `open_projects` mở thẻ Dự án học
  tập như route từ khóa; tool không tạo hay xóa gì

## Tool MCP

Tool MCP cũ của app (server `study_projects`, `http://127.0.0.1:8000/mcp/study_projects`), không chạy thẳng script: `mcp__study_projects__get_project`, `mcp__study_projects__list_project_documents`, `mcp__study_projects__list_projects`, `mcp__study_projects__search_project_documents`.

## Code

`app/skill_runtime/study_projects/` (app); việc của từng tệp ghi ở docstring đầu tệp.

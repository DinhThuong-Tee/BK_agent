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

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. Route từ khóa nhận tin nhắn về dự án học tập.
2. Trả lời dựa trên tài liệu của dự án đó.

## Action và tool

- Route từ khóa (thứ tự 30), chạy trước mô hình hiểu ý định
- Tool của vòng agent (chỉ khi bật `AGENT_MAIN_PATH`, `app/skill_runtime/study_projects/agent_tools.py`): `open_projects` mở thẻ Dự án học
  tập như route từ khóa; tool không tạo hay xóa gì

## Tool MCP

Code đọc dùng lại được của skill này là tool MCP của server `study_projects` (`mcp_servers/study_projects/`, `http://127.0.0.1:8000/mcp/study_projects`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__study_projects__get_project`: Thông tin một dự án học tập (tên, mô tả, hướng dẫn riêng của dự án).
- `mcp__study_projects__list_project_documents`: Danh sách tài liệu đã tải lên một dự án học tập (tên tệp, kích thước, trạng thái đọc).
- `mcp__study_projects__list_projects`: Danh sách dự án học tập của sinh viên (môn học, đồ án…) với id, tên, mô tả.
- `mcp__study_projects__search_project_documents`: Tìm trong tài liệu đã tải lên của một dự án học tập (PDF, Word, slide): trả các đoạn khớp câu hỏi kèm tên tệp và trang/slide.

## Code (`app/skill_runtime/study_projects/`)

Server MCP `mcp_servers` (cổng 8001, `docs/mcp_server_plan.md` bước 4e) có `mcp__mcp_servers__list_projects`,
`mcp__mcp_servers__get_project`, `mcp__mcp_servers__list_project_documents` và
`mcp__mcp_servers__search_project_documents` (chuyển về app, cần app đang chạy); `api_tools.py` đã deprecated.

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `project_advisor.py`
- `project_documents.py`
- `project_routes.py`
- `routing.py`
- `skill.py`

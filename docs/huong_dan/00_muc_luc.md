# BK-Agent: tài liệu học hệ thống từ đầu đến cuối

Dành cho người mới học IT muốn hiểu một hệ thống agent thật: nó giải quyết vấn đề gì, dùng công nghệ gì và vì sao,
từng phần đóng vai trò gì, trong lúc làm đã gặp lỗi gì và sửa ra sao.

## Các chương

| Chương | Nội dung | Đọc khi |
|---|---|---|
| [01. Bài toán và lịch sử](01_bai_toan_va_lich_su.md) | Vấn đề cần giải, ràng buộc, các giai đoạn phát triển, quyết định lớn | Đọc đầu tiên |
| [02. Công nghệ và lý do chọn](02_cong_nghe.md) | Từng công nghệ: vai trò, vấn đề nó giải, phương án đã bỏ, cái giá phải trả | Trước khi mở code |
| [03. Vòng agent](03_vong_agent.md) | LLM, prompt, tool, skill, vòng lặp, trí nhớ, model | Muốn hiểu "trái tim" |
| [04. Hỏi đáp quy chế (RAG)](04_hoi_dap_quy_che.md) | Kho văn bản, cắt đoạn, BM25, vector, RRF, GraphRAG, trích dẫn | Muốn hiểu tìm kiếm |
| [05. An toàn và duyệt hành động](05_an_toan.md) | Xác nhận, idempotency, khóa, prompt injection, PII, sandbox, mail | Trước khi sửa phần ghi dữ liệu |
| [06. MCP và tổ chức mã](06_mcp_va_to_chuc_ma.md) | Server công cụ, đợt tái cấu trúc skill, tầng, kiểm thử | Muốn thêm tính năng |
| [07. Hiệu năng, chi phí, vận hành](07_hieu_nang_va_van_hanh.md) | Token, độ trễ, khởi động, giao diện, tracing, dọn dữ liệu | Muốn tối ưu |
| [08. Nhật ký sự cố](08_su_co_va_cach_sua.md) | Triệu chứng, nguyên nhân, cách sửa, bài học | Muốn học cách gỡ lỗi |
| [09. Đánh giá và hạn chế](09_danh_gia_va_han_che.md) | Số đo chất lượng, cách đo, việc còn dở | Muốn biết hệ thống tốt đến đâu |
| [10. Thực hành đọc code](10_thuc_hanh.md) | Đi từng dòng một công cụ, bài tập, hỏi đáp | Khi bắt tay vào làm |
| [11. Danh mục 80 lỗi review](11_danh_muc_80_loi.md) | Từng lỗi, bài học, trạng thái sửa | Muốn tra cứu, rút kinh nghiệm |
| [12. Dòng thời gian](12_dong_thoi_gian.md) | Từng giai đoạn: làm gì, vướng gì, gỡ ra sao | Muốn hiểu vì sao code thành như hiện nay |
| [13. Đọc `runtime.py`](13_doc_runtime.md) | Vòng agent, từng khối mã | Đang mở code vòng agent |
| [14. Đọc `task_agent.py`](14_doc_task_agent.md) | Nháp, xác nhận, biên nhận | Trước khi sửa việc ghi dữ liệu |
| [15. Đọc `retrieval.py`](15_doc_retrieval.md) | BM25 và luật xếp hạng | Muốn chỉnh tìm kiếm |
| [16. Tệp trên máy, đóng gói và cập nhật](16_tep_dong_goi_cap_nhat.md) | Đọc và sửa tệp an toàn, bộ cài, tự cập nhật | Muốn hiểu bản phát hành |

Bản tóm tắt một trang: [huong_dan_nguoi_moi.md](../huong_dan_nguoi_moi.md).

## Đọc tài liệu này thế nào

- Lần đầu: 01 → 02 → 03, rồi tự mở code theo chương 10.
- Gặp từ lạ: xem bảng thuật ngữ trong bản tóm tắt.
- Mọi số đo đều ghi ngày đo. Số đo cũ không đảm bảo còn đúng với code hiện tại.
- Tài liệu viết ngày 2026-12-23. **Khi tài liệu và code khác nhau, code đúng.**

## Nguồn của phần "đã gặp vấn đề gì"

Phần sự cố lấy từ hồ sơ có thật trong repo, không phải kể lại theo trí nhớ:

- [bk_agent_progress.md](../bk_agent_progress.md): nhật ký công việc của repo này.
- [improvement_progress.md](../lich_su/improvement_progress.md): nhật ký của repo cũ.
- [REVIEW-SKILLS.md](../lich_su/REVIEW-SKILLS.md): review 80 vấn đề (2026-11-25).
- [agent-review.md](../lich_su/agent-review.md): review vòng agent (2026-12-19).
- [mcp_servers/DECISIONS.md](../../mcp_servers/DECISIONS.md), [RISKS.md](../../mcp_servers/RISKS.md).
- `git log --all`.

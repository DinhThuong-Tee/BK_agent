# Việc còn lại sau F4 và G

Danh sách này ghi những việc chưa triển khai. Mỗi mục cần quyết định và cổng
kiểm thử riêng; không suy ra rằng các hệ thống đích đã có trong runtime. Các việc tối ưu viết sẵn thành câu lệnh
`/goal` cho Claude Code nằm ở [optimization_goals.md](optimization_goals.md).

| Nhóm | Việc còn lại | Trạng thái hiện tại |
|---|---|---|
| Router/skill | Commit E dispatch thật từ registry theo từng skill, đối chiếu phản hồi/receipt/route và giữ cờ tắt mặc định đến khi đạt cổng | Hoãn; `SKILL_ROUTER_ENABLED` chỉ chạy shadow. |
| Import | F3 giảm 52 ngoại lệ import còn lại và tháo dần façade/re-export, giữ điểm monkeypatch | Hoãn, cần duyệt riêng. |
| Kho skill | Xem xét hợp nhất `user_skills/` và `app/agent/skills/` khi đã xác định người đọc và đường di trú | Đã đổi tên từ `skill/`, `skills/` (16/11/2026) nhưng chưa gộp; metadata tin cậy đã ở `skills/<skill>/`. |
| Retrieval | Thử hybrid chọn ngữ cảnh top 6, citation top 3 theo BM25 hoặc cross-encoder rerank trên nhánh riêng; đo với model và tập giữ kín khi được phép | BM25 mặc định; hybrid ONNX/RRF tắt vì ngưỡng category top 3 chưa đạt. |
| Cơ sở dữ liệu | Hợp nhất schema tạo khi chạy, cân nhắc di trú kho lịch/skill/hồ sơ; giữ SQLite/PostgreSQL và receipt cũ khi chuyển | Chưa hợp nhất schema; không bỏ nhánh SQLite. |
| Lịch | Hợp nhất kho lịch; định nghĩa gửi bù/bỏ sót của Telegram worker và kiểm tra tránh trùng sau restart | Worker hiện có chính sách gửi riêng; chưa đổi. |
| Phạm vi xác nhận nhắc | Danh sách và nút **Đã kiểm tra** chỉ phù hợp bản cài local một người dùng; chưa có định danh để phân quyền sự kiện theo nhiều người dùng. Cần thiết kế chủ sở hữu và xác thực trước khi dùng chung máy chủ. | Xác nhận chỉ ẩn cảnh báo, không chứng minh đã gửi và không gửi lại. |
| Xác nhận | Nếu nối xóa hồ sơ (`remove_course`, `remove_class`) vào chat, agent hay API thì phải có bước nháp → xác nhận trước | Kiểm tra 2026-11-30: xóa tài liệu dự án đã phải bấm «Xác nhận xóa» lần hai (`ProjectsPage.tsx`, có vitest), xóa dự án phải gõ lại tên. `remove_course`/`remove_class` chưa được gọi ở đâu; `tests/study_profile/test_profile_delete_gate.py` báo lỗi nếu có code gọi chúng mà chưa có bước xác nhận. `/v1/planner/*` đã gỡ (2026-11-16). |
| Hồ sơ/PII | Chưa che: tên một chữ («anh Hùng»), tên không dấu không có dấu hiệu hay sau «thay»/«co» không dấu («thay do an» là «thay đồ án»), địa chỉ không có «địa chỉ:/nơi ở:/quê quán:» đứng trước | 2026-12-09: `tests/study_profile/test_profile_provenance.py` (dữ kiện sinh viên khai chỉ là `user-declared`, chưa code nào ghi `portal-confirmed`), `tests/core/test_model_payload_pii.py` (mọi module gọi model nằm trong danh sách đã xem; tên viết HOA, tên sau «thầy/cô/chị», ngày sinh bị che; câu chào hỏi cũng được che). |
| Mẫu đơn | Đồng bộ đầu mối hard-code trong `TEMPLATES` với nguồn quy chế, kiểm tra mẫu phúc tra thiếu email | Chưa đổi dữ liệu mẫu. |
| Vòng đời skill | Đánh giá đồng bộ nội dung `SKILL.md` tin cậy với hướng dẫn `skills/student_qa/scripts/deepagents/prompt.md`; bổ sung handler thực trước khi đăng ký các skill dự kiến khác | Năm skill nấc 1 đang gọi lại mã cũ. |
| Kiến trúc đích | PostgreSQL toàn phần, React, SSO, MCP, Redis/Elasticsearch (nếu chứng minh được lợi ích) | Chỉ là đề xuất trong [tài liệu thiết kế](student_ai_agent_architecture.md). |

Xem [kiến trúc đang chạy](current_architecture.md) và
[hướng dẫn skill](local_skills.md) để phân biệt các đường hiện hành.

## Việc còn lại về corpus và manifest

- Hai manifest `reports/input_rebuild_manifest.json` và `evals/regulations/corpus_manifest.json` cùng ghi hash corpus; cần hợp nhất hoặc phân vai rõ để tránh lệch phiên bản.
- `scripts/rebuild_input.py` dựng lại từ nguồn biên tập cũ, nên có thể đưa dòng cụt `- Từ 2025:` trở lại; cần sửa nguồn biên tập sau khi đối chiếu nguồn gốc.
- `reports/` bị Git ignore, nhưng `reports/input_rebuild_manifest.json` hiện đã được theo dõi có chủ ý; cần ghi rõ chính sách với các báo cáo còn lại.

---
id: student-qa
name: Hỏi đáp sinh viên
description: |
  Tra cứu học vụ và đời sống sinh viên từ kho tài liệu, trả lời kèm nguồn.
  Dùng khi:
  - mọi câu hỏi kiến thức về quy chế, quy định, thủ tục, điều kiện, mốc thời gian, mức phí, đầu mối liên hệ hay hướng dẫn của Trường
  - chủ đề trong kho: quy chế đào tạo; đăng ký và rút học phần; điểm, đánh giá, đề cương; phúc khảo; bảo lưu, tiếp nhận lại, thôi học; đồ án và tốt nghiệp; loại và chuyển chương trình; tài năng K71; ngoại ngữ và chứng chỉ; tân sinh viên; học phí và công nợ; học bổng; rèn luyện; khen thưởng, kỷ luật, liêm chính, quy định thi; kế hoạch năm học; hồ sơ, thẻ sinh viên, giấy xác nhận; đơn vị hỗ trợ; hệ thống học vụ và tài khoản số; ký túc xá; bảo hiểm y tế; tư vấn tâm lý; xe buýt, gửi xe; thư viện; thực tập; việc làm; trao đổi, sinh viên quốc tế; nghiên cứu khoa học, khởi nghiệp; câu lạc bộ; kỹ năng học tập và công cụ AI; học phần SoICT, Toán Tin (FAMI); GDQP-AN, GDTC; thạc sĩ, tiến sĩ
  - câu hỏi có nhắc tới đăng ký, hủy lớp, đơn, lịch thi, học phí, điểm, nhưng là hỏi quy định chứ không nhờ app làm
  - tình huống giả định hoặc về “sinh viên” nói chung: “sinh viên bị cảnh báo mức 1 đăng ký 24 tín chỉ thì sao”, “nếu thi trượt môn tiên quyết thì…”
  - sinh viên kể tình huống của chính mình, kể cả không có dấu hỏi: “em bị cảnh báo rồi”, “em muốn nghỉ một thời gian”, “em không thích ngành này”, “điểm bị nhập nhầm”, “muốn rút đơn thôi học”
  - bài toán tính theo quy chế: “còn 60 tín chỉ thì mỗi kỳ phải học bao nhiêu”, “CPA 3,195 là loại gì”
  - hỏi tiếp câu trước: “còn K67 thì sao?”, “trường hợp đó nộp ở đâu?”
  - hỏi thủ tục: cần giấy tờ gì, nộp ở đâu, ai xử lý, mất bao lâu, mẫu đơn ở đâu hay link tải biểu mẫu
  Không dùng khi:
  - nhờ app làm việc: tạo/sửa/xóa lịch hay lời nhắc → Lịch cá nhân; đăng ký/hủy lớp → Đăng ký học HUST; soạn đơn/email → Soạn đơn và email
  - lưu hoặc xem dữ kiện học tập của chính mình (“lưu điểm môn IT1110 của mình là B”) → Hồ sơ học tập cá nhân
  - trả lời đồng ý/hủy/tiếp tục một bản nháp đang chờ → Tác vụ sinh viên
lenh: /hoi
---

# Hỏi đáp sinh viên

Tra cứu học vụ và đời sống sinh viên từ kho tài liệu, trả lời kèm nguồn.

## Khi nào dùng

`description` ở đầu file là điều kiện gọi skill: dòng đầu là câu tóm tắt, rồi tới «Dùng khi» và «Không dùng khi»; cả đoạn đi vào prompt hiểu ý định (khối "Các skill").
Câu hỏi mẫu thuộc và không thuộc skill nằm ở `references/cau_hoi_mau.md`.

## Các bước

1. `QuestionRouter` chọn đường `linear` (BM25 + E5), `graph` hoặc `hybrid` (thêm GraphRAG) theo từ khóa.
2. Truy hồi các đoạn quy chế (tool `mcp__student_qa__search_regulations` khi chạy trong vòng agent).
3. Model `answer` viết câu trả lời chỉ từ các đoạn tìm được, luôn kèm nguồn; không đủ căn cứ thì nói rõ.

## Action và tool

- Lệnh cố định: `/hoi`
- Tool chỉ đọc của vòng agent: `mcp__student_qa__search_regulations`

## Tool MCP

Code đọc dùng lại được của skill này là tool MCP của server `student_qa` (`mcp_servers/student_qa/`, `http://127.0.0.1:8000/mcp/student_qa`). Agent cần việc nào thì gọi tool đó, không chạy thẳng script:

- `mcp__student_qa__get_source_document`: Mở nguyên văn một văn bản nguồn của kho quy chế (tên tệp nguồn trong kết quả search_regulations), tùy chọn kèm đoạn cần đánh dấu.
- `mcp__student_qa__search_regulations`: Tra cứu quy chế, quy định, thủ tục của Đại học Bách khoa Hà Nội: trả các đoạn văn bản khớp câu hỏi kèm nguồn.

## Code (`app/skill_runtime/student_qa/`)

Server MCP `mcp_servers` (cổng 8001, `docs/mcp_server_plan.md` bước 4f) có `mcp__mcp_servers__search_regulations`
và `mcp__mcp_servers__get_source_document` (chuyển về app: chỉ mục và GraphRAG nằm trong app, cần app đang chạy).
Vòng agent của app vẫn gọi tên cũ cho tới bước 4h.

Việc của từng tệp ghi ở docstring đầu tệp.

- `agent_tools.py`
- `ambiguity.py`
- `indexing/full_index_quality.py`
- `indexing/indexing_quality.py`
- `indexing/json_graph_extraction.py`
- `links.py`
- `orchestrator.py`
- `regulations/context_selection.py`
- `regulations/embedding_index.py`
- `regulations/embedding_model.py`
- `regulations/graphrag_adapter.py`
- `regulations/hybrid_retrieval.py`
- `regulations/retrieval.py`
- `regulations/routing.py`
- `regulations/search.py`
- `regulations/source_labels.py`
- `retrieval/api.py`
- `runtime_service.py`
- `service.py`
- `skill.py`
- `telemetry.py`

# Kiểm tra qd5445-2025

Nguồn được nhập ở lượt trước (trước 14/11/2026); file này ghi **kiểm tra bổ sung** ngày 14/11/2026, không thay cho việc đối chiếu gốc.

- Nguồn: PDF, https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_QDQC/Hoctap/QCDT_2025_5445_QD-DHBK.pdf; SHA-256 `5aa6141fe77d928d7b8828ee18111d5cfeab9d5db0fa0ebefa23847a62beb77b` — file `source.*` lưu trong thư mục: **khớp**.
- Bản clean: 10 file trong `data/corpus_updates/qd5445-2025/`, 48 mục; frontmatter đủ trường bắt buộc: có.
- `scripts/audit_corpus_sources.py`: câu khớp nguyên văn 460/462; số liệu (con số, ngày) có trong nguồn 213/213.
- Không có số liệu nào trong bản clean vắng mặt ở nguồn. Ngoại lệ (2026-11-23): Điều 5 khoản 6 — bảng quy đổi được dựng lại từ 4 dòng bị dàn phẳng trong lớp chữ PDF (`scripts/import_qd5445.py::grade_table`, mọi giá trị đọc từ 4 dòng đó); cột "Trước khi làm tròn" (vd. D: 3,95 – 4,94) là số **suy ra** từ quy tắc làm tròn một chữ số thập phân ở đầu khoản 6, theo yêu cầu của chủ dự án, không có trong PDF và có ghi chú biên tập đi kèm.
- Chưa so ảnh trang/bảng trong lượt kiểm tra này.

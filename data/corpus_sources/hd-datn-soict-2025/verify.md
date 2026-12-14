# Kiểm tra hd-datn-soict-2025

Nguồn được nhập ở lượt trước (trước 14/11/2026); file này ghi **kiểm tra bổ sung** ngày 14/11/2026, không thay cho việc đối chiếu gốc.

- Nguồn: trang web (HTML), https://soict.hust.edu.vn/dieu-chinh-dieu-kien-dang-ky-hoc-phan-do-an-tot-nghiep.html; SHA-256 `9afef9830b07655b7257c5d86b176ca612e34dcf30e99c6732563acf9bda7576` — file `source.*` lưu trong thư mục: **khớp**.
- Bản clean: 1 file trong `data/corpus_updates/hd-datn-soict-2025/`, 3 mục; frontmatter đủ trường bắt buộc: có.
- `scripts/audit_corpus_sources.py`: câu khớp nguyên văn 0/8; số liệu (con số, ngày) có trong nguồn 4/5.
- Bản clean là bản **tóm lược biên tập** (không chép nguyên văn) nên tỉ lệ câu khớp thấp là bình thường; kiểm tra dựa trên việc mọi số liệu đều có trong nguồn.
- Soát tay số không thấy tự động: Số "30/11/2025" của bản clean có trong nguồn dưới dạng "30.11.2025" (dòng 127 của extracted.txt).
- Chưa so ảnh trang/bảng trong lượt kiểm tra này.

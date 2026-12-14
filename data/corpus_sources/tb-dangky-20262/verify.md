# Kiểm tra tb-dangky-20262

Nguồn được nhập ở lượt trước (trước 14/11/2026); file này ghi **kiểm tra bổ sung** ngày 14/11/2026, không thay cho việc đối chiếu gốc.

- Nguồn: thông báo trên trang web (HTML), https://ctt.hust.edu.vn/DisplayWeb/DisplayKehoach?kehoach=30244; SHA-256 `3da052bd0daf54623681810364e1791466d2ab2b8de6f603f7524f9e69b1d1ba` — file `source.*` lưu trong thư mục: **khớp**.
- Bản clean: 1 file trong `data/corpus_updates/tb-dangky-20262/`, 2 mục; frontmatter đủ trường bắt buộc: có.
- `scripts/audit_corpus_sources.py`: câu khớp nguyên văn 0/8; số liệu (con số, ngày) có trong nguồn 8/9.
- Bản clean là bản **tóm lược biên tập** (không chép nguyên văn) nên tỉ lệ câu khớp thấp là bình thường; kiểm tra dựa trên việc mọi số liệu đều có trong nguồn.
- Soát tay số không thấy tự động: "22/10/2026" là ngày rà soát do lượt biên tập trước ghi ("Tại ngày rà soát 22/10/2026"), không phải số liệu của thông báo; mốc đăng ký "01/10/2026 – 21/10/2026" có trong nguồn.
- Chưa so ảnh trang/bảng trong lượt kiểm tra này.

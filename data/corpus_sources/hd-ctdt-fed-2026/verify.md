# Đối chiếu hd-ctdt-fed-2026 — Chương trình đào tạo Khoa Khoa học và Công nghệ Giáo dục

- Nguồn: trang "Đại học" https://fed.hust.edu.vn/vi/dao-tao/dai-hoc/ (SHA-256 `6af750b06ccc886d…`) và 3 file bản hiện hành được trang chương trình dẫn tới, tải bằng `scripts/fetch_fed_ctdt.py` ngày 2026-11-24 (`files/` gitignored):
  - `ed2_khung_k70.pdf` (ED2, 8 trang): https://drive.google.com/file/d/19FG0zde9pKMYPOV4P_2YOgjxlhIaF9F8/view, SHA-256 `40a956d718a2c113…`
  - `ed3_khung_k70.pdf` (ED3, 6 trang): https://fed.hust.edu.vn/uploads/feed/dao-tao/20251116_khung-ctdt-k70_qlgd.pdf, SHA-256 `5d9b76993d14c7bc…`
  - `ed5_k71.pdf` (ED5, 3 trang): https://drive.google.com/file/d/1u8imc8r0_XkqPDiuxdVS_MQpUGtm0sBg/view, SHA-256 `48ba98fd0f485578…`
- Danh sách chương trình: 3 link chương trình của trang; trang không ghi mã xét tuyển, mã ghép theo tên trong danh mục tuyển sinh 2026 (ghi chú trong bảng).
- PDF: `scripts/importers/_ctdt_pdf.py` (mọi con số assert có trong lớp chữ; lưới học kỳ gộp thành cột "Kỳ học"). Cột "ĐK" (điều kiện/học phần tiên quyết) đứng sau lưới học kỳ của ED3 không được giữ: pdfplumber đọc ô đó thành mảnh vụn. Chỉ so lớp chữ, chưa so ảnh trang.

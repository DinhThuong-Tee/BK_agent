# Đối chiếu hd-ngoaingu-k68-2024 — Quy định ngoại ngữ áp dụng từ K68

- Nguồn: `source.pdf` (24 trang, PDF text, ký số), SHA-256 `baa132856d7ab0ee859948e0f1418bbae93e62fb497149b1e77c5ce0cb0d424f`, trên `ctt.hust.edu.vn`; dẫn từ bài viết
  https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43411 và sổ tay CTSV ("Áp dụng từ khóa K68").
- PDF để trống số QĐ ("Số: /QĐ-ĐHBK"; Quy định ghi "ngày tháng 03 năm 2024"). Chữ ký số trang 1 ngày 08/03/2024 → `issued_on: 2024-03-08`.
- Điều 7: áp dụng từ năm học 2023-2024 cho CTĐT từ khóa 68 trở về sau; quy định cũ còn hiệu lực với khóa 67 trở về trước.
  K70 (qd10728-2025) và K71 (hd-ngoaingu-k71-2026) có quy định riêng → `cohorts: K68–K69`.
- Căn cứ ban hành ghi QĐ 4600 "ngày 19 tháng 06 năm 2023" — khác ngày in trên QĐ 4600 (09/6/2023); xem notes/can-quyet-dinh.md mục 6.
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-ngoaingu-k68-2024.py`.

## Bảng

- 23 bảng ở Phụ lục 1–9 (trang 5–24), lấy từ lớp text PDF (pdfplumber). Ô gộp xác định theo **hình học khung ô**: mỗi ô bị gộp lấy
  nội dung của ô có khung bao trùm (đúng cho gộp dọc lẫn gộp ngang). Tiêu đề hai tầng ghép thành một (vd "TOEIC 4 kỹ năng Nghe",
  "Học phần được miễn/cần học [1]"). Bảng nối trang (Bảng 3.2: trang 7–8; 4.2: 9–10; 5.1: 11–12) được ghép lại.
- **So ảnh toàn trang**: trang 5 (Phụ lục 1), 6 (Bảng quy đổi tiếng Anh, 11 dòng × 15 cột), 17 (Bảng 7.3, ô gộp ngang), 19 (Bảng 8.1,
  ô trống), 20 (Bảng 8.2–8.3, ô gộp dọc DSD1/DSD2), 21 (Bảng 9.1): khớp. Các trang bảng khác là lưới đơn (không gộp) lấy trực tiếp
  từ lớp text — chưa so ảnh từng ô.
- Ô để trống trong bản gốc → "—" kèm chú thích (Phụ lục 1: dòng nhóm "Các chương trình Elitech…", "…hợp tác quốc tế";
  Bảng 8.1: [1]–[3] của Tiếng Đức 5–7; Bảng 8.3: TestDaF, DSD ở A1, C2).
- Giữ nguyên số liệu lạ của bản gốc ở Bảng quy đổi tiếng Anh (cột TOEIC 4 kỹ năng – Đọc): Bậc 3.3 "295÷215", Bậc 3.4 "220÷340";
  "431-449" (dấu gạch) ở TOEFL iTP. Phụ lục 1 đánh số "3." hai lần. Ghi trong notes/can-quyet-dinh.md.
- 14/11/2026: theo quyết định của người dùng (notes/can-quyet-dinh.md mục 10–11), giữ nguyên "295÷215" và "220÷340" và thêm dòng "Ghi chú biên tập" dưới bảng trong bản clean, nói rõ bản gốc ghi như vậy và có thể là lỗi gõ.

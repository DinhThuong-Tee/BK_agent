# Đối chiếu hd-ctdt-fami-2026 — Chương trình đào tạo Khoa Toán - Tin

- Nguồn, tải bằng `scripts/fetch_fami_ctdt.py` ngày 2026-11-24 (`files/` gitignored):
  - `dao-tao-dai-hoc.html` (danh sách chương trình): https://fami.hust.edu.vn/dao-tao/dao-tao-dai-hoc/, SHA-256 `3a75b44b7d9a50be…`
  - `mi1_k70.html` (MI1): https://fami.hust.edu.vn/co-van-hoc-tap/danh-muc-hoc-phan/ctdt-cu-nhan-toan-tin-cho-cac-khoa-tu-k70/, SHA-256 `9a992309e2a86ac0…`
  - `mi2_k70.html` (MI2): https://fami.hust.edu.vn/co-van-hoc-tap/danh-muc-hoc-phan/ctdt-cu-nhan-he-thong-thong-tin-quan-ly-cho-cac-khoa-tu-k70/, SHA-256 `b4e064bbd5f31ae9…`
  - `mi-e22_k71.html` (MI-E22): https://fami.hust.edu.vn/co-van-hoc-tap/danh-muc-hoc-phan/ctdt-cu-nhan-khoa-hoc-tinh-toan-cho-cac-he-thong-thong-minh-tu-k71/, SHA-256 `34fa76398521465d…`
  - `troy-it_2023-2024.pdf` (TROY-IT, 2 trang): https://fami.hust.edu.vn/wp-content/uploads/BSCS-Curriculum-2023-2024-updated.pdf, SHA-256 `738d79eab2ca22a2…`
- Danh sách chương trình: 4 link của trang "Đào tạo đại học"; trang không ghi mã, mã ghép theo danh mục tuyển sinh 2026 (ghi chú trong bảng).
- Bảng khung chương trình trên web (`.article-content`): đọc bảng HTML, ô rowspan/colspan lặp ở mọi hàng/cột nó phủ, dòng tên ngành phủ toàn bảng không tính là tiêu đề cột; qua `scripts/importers/_ctdt_pdf.py` (nhãn nhóm, lưới học kỳ gộp thành cột "Kỳ học", bỏ GDQP-AN/GDTC); mọi con số assert có trên trang.
- TROY-IT: PDF 2 trang (catalog 2023–2024 của ĐH Troy), chỉ so lớp chữ. Đề cương học phần FAMI đã có ở hd-de-cuong-hoc-phan-fami-2025.

# Đối chiếu hd-ctdt-smse-2026 — Chương trình đào tạo Trường Vật liệu

- Nguồn: trang "Đào tạo đại học" https://smse.hust.edu.vn/vi/dao-tao/dao-tao-dai-hoc/ (SHA-256 `03e560a5b72c1857…`) và 5 PDF được các trang chương trình dẫn tới, tải bằng `scripts/fetch_smse_ctdt.py` ngày 2026-11-24 (`files/` gitignored):
  - `ms1_khung_k65.pdf` (MS1, 8 trang): https://smse.hust.edu.vn/uploads/smse/dao-tao/2023_07/mse-k65-khung-ct-cu-nhan-2023-10-19-upload-web.pdf, SHA-256 `9abfd5ece6d1e63f…`
  - `ms2_khung.pdf` (MS2, 4 trang): https://drive.google.com/file/d/1iX4oCXHYmRlFdYl-iN20SCfYAKgDbe4T/view, SHA-256 `95aa50be7f6138e1…`
  - `ms3_khung.pdf` (MS3, 5 trang): https://drive.google.com/file/d/1xw0Yuah69a2qSOnn624DUIVnowpSEWhf/view, SHA-256 `25a917b2f5412ec8…`
  - `ms-e3_program.pdf` (MS-E3, 15 trang): https://drive.google.com/file/d/1-iJ-Sx6ooYzIk5tMsNY9tJNF5zyhWyaM/view, SHA-256 `5131e297b9ab90e8…`
  - `tx1_khung_k67.pdf` (TX1, 10 trang): https://bktextile.hust.edu.vn/documents/71926/0/Khung+CT%C4%90T/74967b23-496a-4b62-8de4-85e3e0f10801, SHA-256 `cb43c60367a19dfd…`
- Danh sách chương trình: các link "CHƯƠNG TRÌNH … - <mã>" của trang; assert đủ 6 mã.
- PDF: `scripts/importers/_ctdt_pdf.py` (chữ ngoài bảng, bảng pdfplumber, lưới học kỳ gộp thành cột "Kỳ học", mọi con số assert có trong lớp chữ; không nhập GDQP-AN/GDTC). Đã so với ảnh trang (`pages/ms1-page3.png`, gitignored): bảng "Khối kiến thức Toán và Khoa học cơ bản" của MS1 khớp (mã, tên, khối lượng, kỳ học). Các file khác chỉ so lớp chữ.
- Hiệu lực: MS1 ghi "áp dụng từ khóa K65", TX1 "từ K67", MS2, MS3, MS-E3 không ghi khóa; MS-E3 là bản tiếng Anh bắt đầu từ mục 3. Program Content. Ghi `chua_xac_nhan_hieu_luc`.
- Chưa nhập: MS5 (chỉ có quyển tích hợp 2022 92 trang và quyển kỹ sư 180 TC).

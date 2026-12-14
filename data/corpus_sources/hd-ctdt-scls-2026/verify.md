# Đối chiếu hd-ctdt-scls-2026 — Khung chương trình đào tạo Trường Hóa và Khoa học Sự sống

- Nguồn: mục Chương trình đào tạo của scls.hust.edu.vn, tải bằng `scripts/fetch_scls_ctdt.py` ngày 2026-11-24 (`files/*.pdf` gitignored); 10 file bản hiện hành (khóa 70, CH1 khóa 71):
  - `qd_ctdt_ky_thuat_hoa_hoc_k71_ct_chuan.pdf` (CH1, 6 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/qd-ctdt-ky-thuat-hoa-hoc-k71-ct-chuan.html, SHA-256 `05ed2e7da7c6f333…`
  - `2026_scls_ch2_cu_nhan_hoa_hoc_k70.pdf` (CH2, 5 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2026-scls-ch2-cu-nhan-hoa-hoc-k70.html, SHA-256 `5fd4c76e7d363832…`
  - `qd_cap_nhat_cttt_hoa_duoc_k70.pdf` (CH-E11, 6 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/qd-cap-nhat-cttt-hoa-duoc-k70.html, SHA-256 `272671719571b4a9…`
  - `2026_scls_che20_hoa_hoc_my_pham_khung_ctdt.pdf` (CH-E20, 5 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2026-scls-che20-hoa-hoc-my-pham-khung-ctdt.html, SHA-256 `fec6d3aa16ffa0c2…`
  - `ctdt_ky_thuat_sinh_hoc_k70_ctdt_chuan.pdf` (BF1, 7 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/ctdt-ky-thuat-sinh-hoc-k70-ctdt-chuan.html, SHA-256 `b54b54476009d78b…`
  - `2025_scls_bf2_cu_nhan_kttp_k70.pdf` (BF2, 15 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2025-scls-bf2-cu-nhan-kttp-k70.html, SHA-256 `35a3bc6cfea306f1…`
  - `2025_scls_bf_e12_cttt_kttp_khung_k70.pdf` (BF-E12, 10 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2025-scls-bf-e12-cttt-kttp-khung-k70.html, SHA-256 `b6496def57fe2f3c…`
  - `2025_scls_bf_e19_cttt_ktsh_khung_k70.pdf` (BF-E19, 5 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2025-scls-bf-e19-cttt-ktsh-khung-k70.html, SHA-256 `0bb28f1a6da61f3c…`
  - `2025_scls_ev1_ktmt_khung_k70.pdf` (EV1, 7 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/2025-scls-ev1-ktmt-khung-k70.html, SHA-256 `a796033b9c7ce5af…`
  - `ctdt_quan_ly_tai_nguyen_va_moi_truong_k70.pdf` (EV2, 6 trang), trang chi tiết https://scls.hust.edu.vn/vi/download/Chuong-trinh-dao-tao/ctdt-quan-ly-tai-nguyen-va-moi-truong-k70.html, SHA-256 `42ce2717e171a993…`
- Không nhập: các bản cũ (K69 trở về trước, kỹ sư 180 TC), quyển tích hợp cử nhân–thạc sĩ K70 của CH1 (đã có quyết định K71), chương trình tài năng 185 trang, thỏa thuận liên kết (quyết định phạm vi ngày 2026-11-24).
- Đã so: `scripts/importers/_ctdt_pdf.py` lấy chữ ngoài bảng (nối dòng PDF, không đổi chữ) và bảng do pdfplumber nhận; mọi con số trong mục được assert có trong lớp chữ của file. Mã học phần bị lớp chữ giãn ký tự ("M I1132") được nối lại; lưới học kỳ (cột 1…n) gộp thành cột "Kỳ học" liệt kê các kỳ có ghi giá trị. Không nhập khối/học phần GDQP-AN và GDTC (mã MIL…, PE…).
- Đã so với ảnh trang (`pages/ev2-page5.png`, gitignored): bảng "Cơ sở và cốt lõi ngành" của EV2 (mã, tên, kỳ học, tín chỉ, phân bố thời lượng) khớp. Các file khác chỉ so lớp chữ.
- "—": ô để trống trên PDF (chú giải dưới bảng). Trang trường không ghi khoa quản lý từng chương trình, nên chỉ ghi cấp trường.

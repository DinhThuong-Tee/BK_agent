# Đối chiếu hd-ctdt-soict-2026 — Chương trình đào tạo SoICT (IT1, IT-E7, IT-E15)

- Nguồn, tải bằng `scripts/fetch_soict_ctdt.py` ngày 2026-11-25 (`files/` gitignored); mỗi file được trang chương trình trên soict.hust.edu.vn dẫn link:
  - `it1_k70.pdf` (IT1, 66 trang, nhập trang [[9, 13], [56, 61]]): https://soict.hust.edu.vn/wp-content/uploads/CTDT-CN.KHMT-K70-V2025.03.28.pdf, dẫn từ https://soict.hust.edu.vn/chuong-trinh-khoa-hoc-may-tinh-ma-tuyen-sinh-it1.html, SHA-256 `ac3155d0287281dd…`
  - `it-e7_v4.4.pdf` (IT-E7, 59 trang, nhập trang [[10, 16], [56, 59]]): https://soict.hust.edu.vn/wp-content/uploads/Quyen_CTDT_CNTT_Global-ICT_v4.4_07Oct2026.pdf, dẫn từ https://soict.hust.edu.vn/chuong-trinh-ky-su-cong-nghe-thong-tin-toan-cau-global-ict.html, SHA-256 `baa3fc4cdf533d13…`
  - `it-e15_v11112025.pdf` (IT-E15, 52 trang, nhập trang [[6, 11], [48, 52]]): https://soict.hust.edu.vn/wp-content/uploads/07.-CNTT-Chuong-trinh-dao-tao-An-toan-Khong-gian-so-Cyber-Security_v11112025_Cu_Nhan.pdf, dẫn từ https://soict.hust.edu.vn/chuong-trinh-elitech-an-toan-khong-gian-so-cyber-security-it-e15.html, SHA-256 `6f3f7aaeb68f9ae8…`
- Chỉ nhập phần chương trình (cấu trúc, danh mục học phần và kế hoạch học tập chuẩn, các trang cập nhật gần nhất); mô tả tóm tắt học phần đã có ở hd-ctdt-hoc-phan-soict-2026.
- Bảng đọc bằng pdfplumber qua `scripts/importers/_ctdt_pdf.py`: nhãn nhóm, lưới học kỳ gộp thành cột "Kỳ học", bỏ GDQP-AN/GDTC; dòng chỉ chứa phần tên bị tràn (tên tiếng Anh trong ngoặc, phần tên tiếng Việt bắt đầu chữ thường) được nối vào tên học phần hoặc nhãn nhóm phía trên. Mọi con số assert có trong lớp chữ của file.
- Đã kiểm tra không có dòng gộp hai học phần (mỗi dòng bảng một mã, trừ ghi chú "Đổi từ IT1110" của IT1108 và các trang cập nhật).
- Lỗi của chính bản PDF, chép nguyên: IT1 dòng 27 IT2022 "Thống kê ứng dụng và quy hoạch thực nghiệm" in kèm tên tiếng Anh "(Introduction to Information Technology and Communication)" (đã so lớp chữ trang 11).
- IT-EP không nhập: bảng học phần của quyển Việt - Pháp bị pdfplumber gộp hai học phần vào một dòng ("31 | 29 | IT2000 | IT3420").

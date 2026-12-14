# Đối chiếu hd-ctdt-sme-2026 — Chương trình đào tạo Trường Cơ khí

- Nguồn: trang "Ngành – chương trình tuyển sinh năm 2026" https://sme.hust.edu.vn/vi/tuyen-sinh/tuyen-sinh-dai-hoc/nganh-chuong-trinh-tuyen-sinh-nam-2025-30.html (SHA-256 `148d59d4f8ae4a6f…`) và 6 PDF, tải bằng `scripts/fetch_sme_ctdt.py` ngày 2026-11-24 (`files/` gitignored):
  - `me1_k70.pdf` (ME1, 6 trang): https://sme.hust.edu.vn/uploads/sme/dao-tao/2026_08/ctdt-chuan-ky-thuat-co-dien-tu_k70.pdf, SHA-256 `cc3abdd9fd31f671…`
  - `me-gu_k70.pdf` (ME-GU, 7 trang): https://sme.hust.edu.vn/uploads/sme/dao-tao/2026_08/update-me-gu-programme-from-k70-onwards.pdf, SHA-256 `5436b9e109341113…`
  - `te3_k70.pdf` (TE3, 8 trang): https://sme.hust.edu.vn/uploads/sme/dao-tao/2025_07/te3-2026-phu-luc-qd-10445-phe-duyet-ctdt-chuan-ky-thuat-hang-khong_k70.pdf, SHA-256 `5d8208e9e0fe8bf2…`
  - `te-ep_k70.pdf` (TE-EP, 8 trang): https://sme.hust.edu.vn/uploads/sme/dao-tao/2025_07/teep-2026-phu-luc-qd-10396-phe-duyet-ctdt-co-khi-hang-khong-pfiev_k70.pdf, SHA-256 `60385f403387933a…`
  - `me2_mo_ta.pdf` (ME2, 4 trang): https://husteduvn-my.sharepoint.com/:b:/g/personal/sme_hust_edu_vn/EW1xJTGkSJpMjGxpaMl3A28BZtV6Bz35DUKngyBU6TIExA?e=DdNKtC, SHA-256 `af69d768caab63fc…`
  - `he1_mo_ta.pdf` (HE1, 4 trang): https://husteduvn-my.sharepoint.com/:b:/g/personal/sme_hust_edu_vn/ESiN4HKvW-9Emw8tv4oX3sIBf7iBIvjF7K763qAcOrg_uQ?e=Q3pE0T, SHA-256 `70ed3b2274fbd625…`
- Bảng khoa → chương trình: đọc bảng HTML của trang, ô rowspan/colspan lặp ở mọi hàng/cột nó phủ; assert mọi giá trị có trong chữ của trang. Chỉ tiêu ME2 trên trang (540) khác danh mục chung (560): ghi chú biên tập nêu cả hai nguồn.
- PDF: `scripts/importers/_ctdt_pdf.py` (chữ ngoài bảng, bảng pdfplumber, mọi con số assert có trong lớp chữ; không nhập học phần GDQP-AN/GDTC). Đã so với ảnh trang (`pages/me1-page3.png`, gitignored): bảng "Toán và Khoa học cơ bản" của ME1 khớp (mã, tên, kỳ, tín chỉ, phân bố); các file khác chỉ so lớp chữ.
- ME2, HE1: bản mô tả chương trình 4 trang trên SharePoint của Trường (link từ trang chương trình), không ghi khóa áp dụng.
- Chưa nhập: ME-E1, ME-LUH, ME-NUT (bản K70 là ảnh scan, chưa có lớp chữ), TE1, TE2, TE-E2 (link OneDrive/SharePoint cá nhân cần đăng nhập hoặc đã gỡ), các bản cũ.

## Bổ sung 2026-11-25 (đợt tìm nguồn ngoài)

- `me-nut_k69-k70.pdf` (ME-NUT, 9 trang, lớp chữ): https://sme.hust.edu.vn/uploads/sme/dao-tao/2026_11/nut-k69.pdf, SHA-256 `d906291dd60fd435…`.
- `me-e1_truoc_k70.pdf` (ME-E1, 4 trang, lớp chữ): https://drive.google.com/uc?export=download&id=1oKaGJ5xoW36uj6wDpc1FLZ6TyVkckwF-, SHA-256 `4e85296c863ae98f…`.
- ME-NUT: trang 1 là quyết định phê duyệt cập nhật CTĐT **chưa ghi số và ngày** ("Số: /QĐ-ĐHBK … ngày tháng năm 2025"), căn cứ Tờ trình 258/TTr-SME ngày 21/08/2025, ghi "được phép áp dụng với các khóa từ K69"; tiêu đề mục ghi đúng như vậy, không lấy số quyết định từ nguồn khác.
- ME-E1: bảng "Danh mục học phần và kế hoạch học tập chuẩn ME-E1" được trang chương trình ME-E1 dẫn với nhãn "trước K70"; bản từ K70 là ảnh scan, chưa nhập.
- Dòng tên tiếng Anh tràn sang đầu trang sau được nối vào mục phía trên (chỉ khi bảng song ngữ); mọi con số assert có trong lớp chữ.

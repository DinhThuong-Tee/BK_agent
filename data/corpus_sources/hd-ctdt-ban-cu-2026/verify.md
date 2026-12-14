# Đối chiếu hd-ctdt-ban-cu-2026 — Chương trình đào tạo bản cũ còn công khai

- Nguồn, tải bằng `scripts/fetch_ctdt_ban_cu.py` ngày 2026-11-25 (`files/` gitignored):
  - `it2_ctdt_2017.pdf` (IT2, 58 trang, nhập trang [[8, 11]]): https://soict.hust.edu.vn/wp-content/uploads/Bachelor-Computer-Engineering-program.pdf, dẫn từ https://soict.hust.edu.vn/chuong-trinh-dao-tao-cong-nghe-thong-tin-ky-thuat-may-tinh-it2.html, SHA-256 `96d4c52b466e1287…`
  - `it-e6_ctdt_2020.pdf` (IT-E6, 66 trang, nhập trang [[10, 16]]): https://soict.hust.edu.vn/wp-content/uploads/Bachelor-Hedspi-program.pdf, dẫn từ https://soict.hust.edu.vn/chuong-trinh-ky-su-cong-nghe-thong-tin-viet-nam-nhat-ban-hedspi.html, SHA-256 `bc0540aca6e05da7…`
  - `ms5_ctdt_2020.pdf` (MS5, 92 trang, nhập trang [[11, 18]], dừng ở nhóm `D\. Kiến thức ngành rộng`): https://smse.hust.edu.vn/uploads/smse/dao-tao/2023_07/ctdt-cu-nhan-thac-si-kh-kt-in_song-ngu.03.03.2022.pdf, dẫn từ https://smse.hust.edu.vn/vi/dao-tao/dao-tao-dai-hoc/chuong-trinh-ky-thuat-in-6.html, SHA-256 `8031a03d8c13b8cf…`
  - `fl2.html` (FL2): https://sofl.hust.edu.vn/nganh-fl2, SHA-256 `11f435bbfcccf176…`
- Năm chương trình theo bìa từng file: IT2 "Chương trình giáo dục đại học 2017", IT-E6 "2020", MS5 "Chương trình đào tạo tích hợp 2020" (file ngày 03.03.2022, do Viện Kỹ thuật Hóa học ban hành khi mã còn là CH3). FL2: bảng trên trang ngành, dùng mã lý luận chính trị SSH1110/SSH1120/SSH1050/SSH1130 (trước bản sửa 2021). Không trang nào ghi khóa còn áp dụng → `chua_xac_nhan_hieu_luc`, mọi tiêu đề có "bản cũ".
- Bảng đọc bằng `scripts/importers/_ctdt_pdf.py` (PDF) và `html_table_rows` (FL2); mọi con số assert có trong lớp chữ/trang. MS5 dừng trước khối "D. Kiến thức ngành rộng" (phần thạc sĩ là nội dung sau đại học).
- Không nhập: IT-E10 (bản 2019 chỉ có đề cương, file tổng quan 2025 tải về không phải PDF), EM2 (sổ tay học phần ~330 trang), EM-E13 (kế hoạch K65–66).
- Lịch sử cập nhật của IT2, IT-E6 không nhập: phần chữ chạy thành một đoạn dài vượt giới hạn mỗi file.

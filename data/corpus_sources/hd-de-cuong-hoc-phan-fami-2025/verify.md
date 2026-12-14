# Đối chiếu hd-de-cuong-hoc-phan-fami-2025 — Đề cương học phần FAMI (Khoa Toán - Tin)

- Nguồn: trang https://fami.hust.edu.vn/de-cuong-mon-hoc/ ("Tài liệu học tập (Đề cương, bài giảng, bài tập)", fami.hust.edu.vn), tải bằng `scripts/fetch_fami_syllabi.py` ngày 2026-11-14; SHA-256 trang `693aa1b50acf77d7c6a4399a12816b35e089c6c9553ff9df1674e8ba92014f1d`.
- Trang có 56 link mã học phần. Đa số là thư mục Google Drive (đề cương + slide + bài tập); script đọc danh sách công khai của thư mục và lấy file PDF duy nhất không phải slide/bài tập/đề minh họa. Tên file, Drive id, ngày sửa đổi trên Drive và SHA-256 từng file ghi trong `meta.json`. 55 file PDF có lớp chữ.
- Không lấy được: MI2020_Xacsuatthongke_KSTN (not a PDF (HTTP 404, 1652 bytes)).
- Không có ngày ban hành; tên file đa số ghi "năm học 2025 - 2026" hoặc "2025.1", một số bản "2024.1.0"/"2024.2.0" → `validity: chua_xac_nhan_hieu_luc` (năm học hiện tại 2026-2027).
- Đã so:
  - Bảng "Thông tin chung" (mẫu 2025) lấy bằng pdfplumber, ô nguyên văn; bỏ dòng phương pháp giảng dạy và ghi chú độ dài tiết. Mẫu 2024 (file 6, 9, 10, 33, 55): lấy nguyên văn phần 1–2 của lớp chữ.
  - Bảng đánh giá: ô nguyên văn; ô gộp dọc (file 6, 9) lặp lại ở mỗi dòng — đã xem ảnh bảng file 9 (A1.2, "Bài kiểm tra dưới dạng trắc nghiệm", "30%" gộp 2 dòng); bảng nối sang trang sau (file 51–56) được ghép, dòng bị cắt ngang trang ("(Midterm Examination)", "(Online quiz)") nối vào dòng trước. Assert tổng tỉ trọng cấp cao nhất = 100 cho cả 55 file.
  - Mọi con số trong mỗi mục có trong lớp chữ của file tương ứng (assert).
  - Xem ảnh: trang 1 file 41 (MI1140Q) — bảng thông tin chung khớp; trang 1 file 3 (MI2020E) — ô khối lượng đúng là "Credits – 3.25 ECTS" (bản gốc không ghi số tín chỉ).
- Tên chương (quyết định 25c): lấy từ cột "Nội dung"/"Content"/"Topics" của bảng nội dung giảng dạy, gồm cả phần bảng nối ở các trang sau; bỏ "Bài tập Chương N"; tên chương dừng trước mục con ("1.1", "I.1."), phần "A. …" và tiêu đề tiếng Anh. Assert cho cả 55 file: số chương (Ả Rập hoặc La Mã) liên tiếp 1..N và N = số chương lớn nhất trong lớp chữ; mỗi tên 3–20 từ. Đã đọc lại toàn bộ 253 dòng tên chương. Ba tên lớp chữ mất ký hiệu toán đã chép từ ảnh trang: file 48, 49 chương 5 "Không gian Euclid ℝⁿ và dạng toàn phương"; file 54 chương 3 "Giải gần đúng phương trình f(x) = 0" (đánh dấu "[đã chép tay từ ảnh trang…]"). File 10 (MI2034) ghi chương 6 là "Chương VI. Phân tích hồi quy" (giữ nguyên).
- Không nhập: chuẩn đầu ra, ma trận kiểm tra, mục con và kế hoạch giảng dạy theo tuần.

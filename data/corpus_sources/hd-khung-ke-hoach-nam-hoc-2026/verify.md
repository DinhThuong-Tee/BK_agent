# Đối chiếu hd-khung-ke-hoach-nam-hoc-2026 — Phụ lục Khung kế hoạch năm học 2026-2027

- Nguồn: PDF 1 trang khổ ngang (1190×842 pt), có lớp chữ, trên Google Drive (https://drive.google.com/file/d/1ShQDPumy__jPc-ZZXRqucwvUh_voUTIZ/view), SHA-256 `93662ecdfdef3c892be6d520377bcb48c2752d6c21bfb8dda9a71dcf1be48be2`; dẫn từ bài sổ tay CTSV
  https://ctsv.hust.edu.vn/so-tay-sv/77/ke-hoach-dao-tao-nam-hoc-2026-2027-va-cac-nam-truoc (DocumentID 77, "Chi tiết khung kế hoạch năm học 2026-2027 xem TẠI ĐÂY"). Số và ngày quyết định để trống.
- Bảng tuần 1–53 (31/8/2026 → 30/8/2027; hai dòng cuối là tuần 1–2 năm học 2027-2028 dự kiến): chữ trong ô lấy từ lưới bảng pdfplumber
  (ô gộp lấp theo tọa độ ô). Cột tuần/ngày bên phải được assert trùng cột bên trái ở cả 53 dòng.
- Khối màu: một khối tô màu (khối QPAN 3 tuần màu vàng; khối "NGHỈ HỌC KỲ HÈ", "HỌC KỲ HÈ TTKT, TTKS, ĐATN" màu cam) chỉ in nhãn ở một ô;
  ô trống lấy nhãn của dải ô cùng màu liền kề trong cùng cột. Ô K71 trống tô vàng mà dải bị tuần Tết cắt khỏi nhãn (nhóm 1 tuần 25–26)
  ghi "QPAN" vì ô "QPAN" trong bảng ký hiệu có đúng màu (1, 1, 0) (assert). Ô trống tô cam của K71 nhóm 1 tuần 47–48 (sau khối QPAN,
  không có nhãn trong dải) ghi "—".
- Đã so ảnh trang (render 3×, `pages/`): toàn trang, vùng tuần 40–53 (khối QPAN hè của nhóm 1–3, khối hè, TTKT/ĐATN/TTKS, D, BVTN) và các
  bảng cuối trang (tốt nghiệp đại học, thu học phí): khớp. Lịch QPAN K71 theo nhóm là bảng tổng hợp từ cột K71 (ghi rõ trong mục).
- Bảng cuối trang chép theo lớp chữ (mọi giá trị assert có trên trang): ngày nghỉ lễ; đợt xét tốt nghiệp (ô "24-25/4/2027" gộp cho đợt 2025.3
  và 2026.1, lặp lại); thu học phí (kỳ 2026.3 một khoảng "12/7 - 18/7/2027" gộp hai cột, lặp lại).
- Không nhập: mã hoạt động theo từng khóa thạc sĩ (2023B–2027A) và tiến sĩ (2023–2027); chỉ nhập cột mốc sau đại học (topic 33).

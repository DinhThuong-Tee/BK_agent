# Đối chiếu hd-mien-giam-hoc-phi-2025 — Quy định miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập

- Nguồn: `source.pdf` (19 trang, PDF text, ký số), SHA-256 `73cd5a03469a05a02dbb637bb52c33d2a0061c1ddd2dd704c88742a77e7f85de`.
- Link Google Drive `1NZx3Vbr632AyoRY-989ZKaFzabWprBrd` nằm trực tiếp trong mục 10 của trang
  https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung (`linked_from.html`, script kiểm tra link có trên trang).
- PDF để trống số quyết định ("Số: /QĐ-ĐHBK … năm 2025"). Chữ ký số trang 1 ngày 03/10/2025 → 06/10/2025;
  `issued_on: 2025-10-06` là ngày ký cuối trên trang 1, không phải ngày in trên văn bản.
- Quyết định Điều 2: hiệu lực từ ngày ký, áp dụng từ năm học 2025-2026; QĐ 5776/QĐ-ĐHBK ngày 18/7/2023 hết hiệu lực.
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-mien-giam-hoc-phi-2025.py`.

## Cấu trúc

- Trang 1–2: Quyết định Điều 1–3. Trang 3–8: Quy định Chương I–V, **Điều 1–13 liên tục** (assert). Trang 9 trống
  (chỉ số trang). Trang 10–14: Phụ lục I–IV (mẫu đơn, bản kê khai cư trú) — nhập nguyên văn, các dòng chấm điền
  được rút gọn thành "……". Trang 15–19: Phụ lục V.
- Lớp text có dấu đúng: `repair_vietnamese` không đổi ký tự nào (assert).

## Bảng Phụ lục V — số tín chỉ học phí (TCHP)

- Phần I "Các chương trình đào tạo từ Khóa 69 trở về trước": TT 1–82. Phần II "từ Khóa 70 trở đi": TT 1–70 (assert liên tục).
- 152 dòng × 4 cột = 608 ô, đã so **từng dòng** với `pages/page-15.png` … `page-19.png`: khớp. Nhóm ngành chỉ gồm
  I, III, IV, V, VII; Số TCHP đều là số nguyên (assert). Không có ô trống, không có ô gộp.
- Ô mẫu có assert: I.2 CTTT Phân tích kinh doanh III 69; I.72 Quản lý công nghiệp (EM-NU) V 49; II.31 CTTT Kỹ thuật y sinh V 72;
  II.70 Tiếng Trung Khoa học và Công nghệ VII 56.
- Bảng được chia thành các mục 21 dòng, mỗi mục lặp lại tiêu đề cột và phạm vi khóa.

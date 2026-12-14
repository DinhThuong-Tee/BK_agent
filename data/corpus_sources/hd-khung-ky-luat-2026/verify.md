# Đối chiếu hd-khung-ky-luat-2026 — Khung xử lý kỷ luật sinh viên 2026

- Nguồn: `source.pdf` (6 trang, PDF text, ký số), SHA-256 `0745b2c6fbe476cc873137322addce3e1734beca9ccd2ceeba2be137f3d4c298`.
- Link Google Drive `1AoQBJmOPzb47O6tVG-JFVYlCkdOtdC1u` nằm trực tiếp trong trang
  https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026 (`linked_from.html`).
- PDF để trống số và ngày quyết định. Chữ ký số trang 1 có mốc 27/08 và 28/08/2026, nên `issued_on` để `null`;
  `effective_from` ghi "ngày ký (chữ ký số ngày 27–28/08/2026)". Không suy số quyết định.
- Văn bản căn cứ "Quy chế công tác sinh viên … Quyết định số 10370/QĐ-ĐHBK ngày 23/8/2026" (dùng để định danh `qd10370-2026`).
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-khung-ky-luat-2026.py`.

## Bảng (trang 2–6)

- Đã render `pages/page-2.png` … `page-6.png` và so **từng dòng, từng ô** với bảng pdfplumber: khớp toàn bộ.
- 4 nhóm, 31 hành vi: I (11), II (4), III (6), IV (10). 31 × 7 cột = **217 ô** đã đối chiếu.
- Nhóm IV tiếp nối liền từ cuối trang 4 sang trang 5 (TT IV.1–IV.10 liên tục).
- Ô trống trong PDF có nghĩa "không quy định lần vi phạm cho hình thức này"; được ghi `—` và giải thích bằng câu ngay trên
  mỗi bảng. Không có ô gộp hay ô gạch chéo.
- Các ô mẫu có assert trong importer và unittest `tests/test_ctsv_2026.py`: I.1 (khiển trách lần 2, cảnh cáo lần 3, lần 1 xử
  lý theo Quy chế đào tạo), I.5 (AI không được phép: đình chỉ lần 1 — 1 học kỳ, buộc thôi học lần 2), I.7 (thi hộ: đình chỉ
  1 năm học), I.10, II.1, III.1 (hút thuốc: khiển trách lần 3, cảnh cáo lần 4), III.2, IV.5 (đánh nhau: cảnh cáo lần 1,
  đình chỉ lần 2 — 1 năm học, buộc thôi học lần 3), IV.6, IV.10.
- Chú thích "*Số lần vi phạm được xác định đối với cùng một hành vi trong toàn khóa học…" (trang 6) được giữ nguyên.
- Lớp text có dấu đúng: không sửa âm tiết nào.

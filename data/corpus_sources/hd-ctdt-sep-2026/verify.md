# Đối chiếu hd-ctdt-sep-2026 — Chương trình đào tạo Khoa Vật lý Kỹ thuật

- Nguồn, tải bằng `scripts/fetch_sep_ctdt.py` ngày 2026-11-24 (`files/` gitignored):
  - `ph1.html` (trang chương trình PH1): https://sep.hust.edu.vn/dao-tao/he-dai-hoc/chuong-trinh-vat-ly-ky-thuat-ma-tuyen-sinh-ph1.html, SHA-256 `49ebbe24868a7f9a…`
  - `ph2.html` (trang chương trình PH2): https://sep.hust.edu.vn/dao-tao/he-dai-hoc/chuong-trinh-dao-tao-ky-thuat-hat-nhan-ph2.html, SHA-256 `f16d0196bd7be9ec…`
  - `ph3.html` (trang chương trình PH3): https://sep.hust.edu.vn/dao-tao/he-dai-hoc/chuong-trinh-dao-tao-dai-hoc-vat-ly-y-khoa-ph3.html, SHA-256 `3eddd064e8b3bff8…`
  - `khung_ph1.html`: https://sep.hust.edu.vn/dao-tao/khung-ctdt/cu-nhan-vat-ly-ky-thuat.html, SHA-256 `0702cad5eeddf74d…`
  - `khung_ph2.html`: https://sep.hust.edu.vn/dao-tao/khung-ctdt/cu-nhan-ky-thuat-hat-nhan.html, SHA-256 `078075ae9b1ae063…`
  - `khung_ph3.html`: https://sep.hust.edu.vn/dao-tao/khung-ctdt/cu-nhan-vat-ly-y-khoa.html, SHA-256 `a8d668d9832c38e6…`
- Danh sách chương trình: mỗi trang chương trình có đúng một mã "MÃ XÉT TUYỂN: PHn" (assert) và đúng một link "Khung CTĐT" (assert), link đó trỏ tới trang khung tương ứng.
- Bảng khung (`.entry-content`, 2 bảng mỗi trang): bảng tổng quan theo khối kiến thức (ô colspan lặp sang cột bên cạnh) và bảng học phần, đọc qua `scripts/importers/_ctdt_pdf.py` (`html_table_rows`, nhãn nhóm, lưới học kỳ gộp thành cột "Kỳ học", bỏ GDQP-AN/GDTC); mọi con số assert có trên trang.
- Hiệu lực: trang không ghi bảng áp dụng cho khóa nào. Trang PH1 có tiêu đề "Khung chương trình tổng quan từ K70" nhưng không có bảng dưới tiêu đề đó; bảng tổng quan có tiêu đề "K69". Vì vậy `validity: chua_xac_nhan_hieu_luc` và mỗi mục có ghi chú biên tập. Bảng học phần PH2 dùng mã học phần lý luận chính trị SSH1110, SSH1120, SSH1050, SSH1130 (PH1 và PH3 dùng SSH1111–SSH1151); nhập nguyên như trang, không suy ra khóa.
- Không so với bản in hay quyết định ban hành của Đại học; chỉ so với trang web của khoa.

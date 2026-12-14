# Đối chiếu hd-hoc-bong-tdn-2026 — Quy định học bổng Trần Đại Nghĩa, hỗ trợ rủi ro đột xuất, hỗ trợ lãi suất vay vốn

- Nguồn: `source.pdf` (16 trang, PDF text, ký số), SHA-256 `425b12cfbefffd4aea03d484b44dcdb15f96f36a3e91e4cd545dca1b3ef5d1a5`.
- Link Google Drive `1-8jXP7H6J4Rgya4MDknTEynVIr1Oar-A` nằm trực tiếp trong mục 9 của
  https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung (`linked_from.html`).
- PDF để trống số, ngày quyết định. Chữ ký số trang 1 ngày 01/10/2026 → 02/10/2026 → `issued_on: 2026-10-02`.
- Điều 15: áp dụng từ HK1 năm học 2026-2027; thay thế Quy định ban hành theo QĐ 10662/QĐ-ĐHBK ngày 30/8/2026 (nguyên văn).
- Căn cứ ban hành dẫn "Quy chế công tác sinh viên … Quyết định số 10370/QĐ-ĐHBK ngày 23/8/2026" — thêm một văn bản ký số
  xác nhận số QĐ của qd10370-2026.
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-hoc-bong-tdn-2026.py`.

## Nội dung

- Quyết định Điều 1–2; Quy định Chương I–V, **Điều 1–15 liên tục** (assert). Lớp text dấu đúng (`repair_vietnamese` không đổi gì).
- Số liệu có assert, so ảnh `pages/page-4.png` (Điều 7–9): khớp — GPA ≥ 2,0 và ĐRL ≥ 50 (Điều 5); không xét nếu đã nhận học bổng
  khác > 10 triệu/học kỳ (SV) hoặc > 20 triệu/năm (HVCH, NCS); mức 50%/100% học phí (SV), 50/25 triệu đồng/năm học (HVCH, NCS);
  hỗ trợ rủi ro 5.000.000 hoặc 10.000.000 đồng/lần, tối đa 01 lần/học kỳ; nộp hồ sơ 7 tuần đầu học kỳ; hỗ trợ lãi suất khoản vay
  tối đa 75 triệu/kỳ (SV), 200 triệu/năm (HVCH, NCS), khoản vay phát sinh từ 01/9/2026.
- Phụ lục I–VI là mẫu đơn trống: chỉ ghi tên mẫu (6 mục, assert). Điều 6 (HVCH, NCS) đưa vào topic 33_sau_dai_hoc;
  Điều 10–11 (rủi ro đột xuất, lãi suất vay vốn) vào 11_hoc_phi.

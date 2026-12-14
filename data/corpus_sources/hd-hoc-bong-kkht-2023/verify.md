# Đối chiếu hd-hoc-bong-kkht-2023 — Quy định xét cấp học bổng khuyến khích học tập

- Nguồn: `source.pdf` (3 trang, PDF text, ký số), SHA-256 `29c96417f6bdd3e649caf212bea546383bc6f6f3b0841ca80bb8e2bd5d81ab09`.
- Tệp nằm trên OneDrive của HUST (`husteduvn-my.sharepoint.com`, tài khoản `@hust.edu.vn`), link nằm trực tiếp trong mục 8
  "Quy định về Học bổng Khuyến khích học tập" của https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung
  (`linked_from.html`; script kiểm tra link có trên trang). Đây là OneDrive, không phải Google Drive: cần người dùng xác nhận
  chấp nhận cùng nguyên tắc "tệp được trang *.hust.edu.vn dẫn trực tiếp".
- PDF để trống số, ngày quyết định ("ngày / /2023"). Chữ ký số trang 1 ngày 17/07/2023 → 18/07/2023 → `issued_on: 2023-07-18`.
- Điều 7: hiệu lực từ đợt xét HK1 năm học 2023-2024. Không tìm thấy văn bản KKHT mới hơn trên trang HUST (danh mục ĐTĐH,
  sổ tay CTSV); nhưng chưa có xác nhận hiệu lực cho năm học 2026-2027 → `validity: chua_xac_nhan_hieu_luc`.
  QĐ 3258/QĐ-ĐHBK-CTSV năm 2022 (bản scan trên ctt.hust.edu.vn) không nhập: bị Điều 7 thay thế.
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-hoc-bong-kkht-2023.py`; so ảnh `pages/page-3.png` (Điều 4–7): khớp.

## Nội dung

- Quyết định Điều 1–2; Quy định **Điều 1–7 liên tục** (assert). Không có bảng.
- Số liệu có assert: quỹ 8% học phí; loại C GPA ≥ 2,5 & ĐRL ≥ 65; B ≥ 3,2 & ≥ 80; A ≥ 3,6 & ≥ 90; B = 1,2 lần, A = 1,5 lần mức C;
  không xét nếu đăng ký < 15 TC ở kỳ lấy điểm (trừ HK1 năm thứ nhất) hoặc < 6 TC ở kỳ cấp; công bố chậm nhất tuần 10.
- Ghi chú tham khảo `quy_dinh_hoc_phi` mục KKHT có cùng ngưỡng (A ≥3.6/≥90/150%, B ≥3.2/≥80/120%, C ≥2.5/≥65/100%): không mâu thuẫn.
- 14/11/2026: `validity` đổi từ `chua_xac_nhan_hieu_luc` sang `hien_hanh` theo quyết định của người dùng (notes/can-quyet-dinh.md mục 2–3; sổ tay CTSV vẫn dẫn văn bản này). Không có văn bản mới xác nhận hiệu lực.

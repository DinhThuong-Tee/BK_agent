# Đối chiếu hd-danh-muc-ctdt-2026 — Danh mục các chương trình đào tạo, chỉ tiêu, phương thức và mã xét tuyển (2026)

- Nguồn: PDF https://hust.edu.vn/uploads/sys/tuyen-sinh/2026_05/danh-muc-chuong-trinh-dao-tao-2026.pdf, dẫn từ trang "Các ngành/chương trình tuyển sinh Đại học năm 2026" (hust.edu.vn, link "TẠI ĐÂY"); tải bằng `scripts/fetch_hust_sources.py` ngày 2026-11-24; `source.pdf` (gitignored) SHA-256 trong `meta.json`. 4 trang, có lớp chữ, không chữ ký.
- Đã so: `scripts/importers/import_hd-danh-muc-ctdt-2026.py` đọc từng chữ của lớp chữ PDF (pdfplumber) và dựng bảng; assert đủ 68 hàng đánh số 1–68 và tổng chỉ tiêu bằng dòng "Tổng chỉ tiêu: 9.880" của PDF.
- Đã so với ảnh trang (`pages/page-1.png`, `page-3.png`, gitignored, 90 dpi): ký tự U+F0D6 ở cột XTTN, ĐGTD là dấu "√"; tổ hợp in đậm (Toán hệ số 2 theo ghi chú cuối PDF) khớp ảnh ở 19 hàng trang 1 và 21 hàng trang 3; trang 2 và 4 chỉ so lớp chữ (đậm theo tên font).
- Tên hàng 67 trong PDF xuống dòng quanh ô số; importer ghép lại. Dấu cách trước dấu phẩy do ghép chữ được bỏ ("Hoa Kỳ, do" như PDF).
- Ghi chú về XTTN (xét tuyển tài năng), ĐGTD (đánh giá tư duy) ở cuối mỗi bảng là giải nghĩa viết tắt, không phải chữ của PDF.

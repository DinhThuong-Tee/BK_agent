# Đối chiếu qd10370-2026 — Quy chế công tác sinh viên 2026

- Nguồn: `source.pdf` (24 trang, PDF text, ký số), SHA-256 `f0362ab2dbab9e413a8b344a2cb5be30b3283a278582fb7d40b9e889c1c8738b`.
- Link Google Drive `1wtSTDkVI5m_zaWTIWnv32FF521859gZu` nằm trực tiếp trong nội dung trang
  https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026 (lưu ở `linked_from.html`, lấy qua API
  `GetWebTitleInfo` của ctsv.hust.edu.vn bằng `scripts/fetch_ctsv_2026.py`).
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_qd10370-2026.py`.

## Số và ngày quyết định

Trang 1 và trang 2 của PDF để trống số và ngày ("Số: /QĐ-ĐHBK", "ngày tháng năm").
Số **10370/QĐ-ĐHBK ngày 23/8/2026** được lấy từ phần căn cứ của hai văn bản ký số khác của Đại học,
cùng được dẫn từ sổ tay CTSV:

- `hd-khung-ky-luat-2026`, trang 1: "Căn cứ Quy chế công tác sinh viên ban hành theo Quyết định số 10370/QĐ-ĐHBK ngày 23/8/2026".
- `hd-ren-luyen-2026`, trang 1: "Căn cứ Quy chế Công tác sinh viên … ban hành theo Quyết định số 10370/QĐ-ĐHBK ngày 23 tháng 8 năm 2026".

Chữ ký số trên trang 1 của PDF này có mốc 21/08, **23/08** và 24/08/2026 (trường `/M`, xem `meta.json`), khớp với ngày được viện dẫn.

## Cấu trúc và kiểm tra

- Quyết định ban hành: Điều 1–2 (trang 1). Quy chế: Chương I–VIII, **Điều 1–52 liên tục** (assert trong importer).
- Tên Điều bị ngắt dòng trong PDF (Điều 16, 43, 49, 50) được nối lại; đã so với PDF.
- Không có bảng (pdfplumber nhận các khối chữ thành bảng 1 cột; không dùng).
- Lớp text có dấu tiếng Việt đúng: `repair_vietnamese` không sửa âm tiết nào; bất biến ký tự (chỉ đổi khoảng trắng) đạt.
- Đã loại số trang in ở đầu mỗi trang và khối "Nơi nhận/chữ ký".
- Toàn bộ thân các Điều khớp ký tự với lớp text PDF, chỉ khác khoảng trắng/ngắt dòng (`normalize_pdf_lines` assert so
  chuỗi đã bỏ khoảng trắng). Đã đọc đối chiếu trực tiếp Điều 23, 30, 31, 32, 33, 34 và 52 trong bản kết quả.

## Phân bổ topic

| Topic | Điều |
|---|---|
| 01_quy_che | Quyết định Điều 1–2; Điều 1–5, 35–39, 52 |
| 14_ky_luat | 6, 10, 11, 26–34 |
| 13_ren_luyen | 21–25 |
| 17_don_vi_lien_he | 40–51 |
| 11_hoc_phi | 12, 20 |
| 21_tu_van_tam_ly | 13, 18 |
| 27_nghien_cuu | 14, 15 |
| 28_hoat_dong | 8, 9, 16 |
| 25_viec_lam | 17 |
| 16_ho_so_giay_to | 7 |
| 19_nha_o | 19 |

## Thay thế và mâu thuẫn với ghi chú cũ

- Điều 52 khoản 2: thay thế Quy chế Công tác sinh viên đại học hệ chính quy, QĐ 2727/QĐ-ĐHBK ngày 13/3/2025.
- Ghi chú tham khảo S043 (`quy_dinh_ky_luat.md`), 3 mục được chuyển sang `superseded`:
  - "Các mức xử lý kỷ luật (tăng dần)": ghi buộc thôi học khi "bị cảnh báo học tập quá số lần quy định" — Điều 30
    khoản 2d chỉ quy định buộc thôi học do vi phạm kỷ luật; buộc thôi học do kết quả học tập thuộc Quy chế đào tạo.
  - "Quy trình giải trình và khiếu nại": "05 – 07 ngày làm việc" nộp đơn giải trình — Điều 31 quy định sinh viên làm bản
    tự kiểm điểm; Hội đồng kỷ luật họp trong 10 ngày làm việc kể từ ngày được thành lập.
  - "Đơn vị tiếp nhận và thời hạn xử lý": "15 đến 30 ngày làm việc", "Phòng CTSV" — Điều 34: theo pháp luật về khiếu nại
    và quy định của Đại học; đơn vị là Ban Công tác sinh viên.
- Giữ lại các mục S043 mang tính hướng dẫn thao tác ("Phân biệt các loại việc…", "Checklist…").

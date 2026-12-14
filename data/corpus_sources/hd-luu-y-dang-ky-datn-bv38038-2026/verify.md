# Đối chiếu hd-luu-y-dang-ky-datn-bv38038-2026 — Một số lưu ý khi sinh viên đăng ký ĐATN

- Nguồn: trang web https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38038 (ctt.hust.edu.vn, bài viết 38038), tải bằng `scripts/fetch_ctt_pages.py` ngày 2026-11-14;
  `source.html` (gitignored) SHA-256 `f361e33caf69a86b36f16db588cad49ebf4af297b779be0642c0cc83342e9373`. Chữ của trang chỉ là tiêu đề; nội dung là **một ảnh PNG nhúng** (base64, 1076×3327 px),
  lưu ở `pages/image-1.png` (gitignored).
- Trang **không ghi ngày đăng** → `validity: chua_xac_nhan_hieu_luc`, `issued_on: null`; năm 2026 trong `source_id` là năm truy cập
  (quyết định 14/11/2026, notes/can-quyet-dinh.md mục 14). Dấu hiệu thời điểm **trong ảnh**: "Mức học phí chương trình thạc sĩ (năm học 2020-2021)";
  tên đơn vị "Viện …"; cổng `ctt-daotao.hust.edu.vn`. Không dùng các dấu hiệu này để suy ra ngày đăng.
- Không OCR: toàn bộ chữ trong ảnh được **chép tay khi xem ảnh** vào `data/corpus_updates/<id>/<id>.ocr.txt` ("[đã chép tay từ ảnh trang 1]").
  Bảng 42 dòng được xem ở mức phóng to 1,5 lần (2 lượt: STT 1–21, 22–42); đã so từng ô STT, Viện, Mã học phần, Tên học phần, Khối lượng.
- Sơ đồ 3 phương án chép thành bảng (mỗi cột một phương án, mỗi dòng một khung theo thứ tự trên xuống; bỏ mũi tên). "—" = phương án đó
  không có khung tương ứng trong ảnh (không phải ô để trống của một bảng). Gạch đầu dòng "•" chép thành "-"/"+"; ô nhiều dòng dùng ";".
- Giữ nguyên như ảnh: "Thạc sỹ"/"Thạc sĩ" (cả hai cách viết), "Da giầy", "( Kỹ thuật hạt nhân)", "720,000 đ", dòng "Chú ý" thiếu dấu ")" ở cuối.
- Phần chương trình thạc sĩ (thời gian, tín chỉ, học phí, hỗ trợ nghiên cứu) ghi vào topic `33_sau_dai_hoc` (`applies_to.level: [thac_si]`);
  phần đăng ký ở năm thứ 4 và danh mục mã ĐA vào `06_datn_tot_nghiep`.

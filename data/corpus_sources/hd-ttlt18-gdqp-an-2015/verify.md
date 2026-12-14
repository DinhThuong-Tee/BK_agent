# Đối chiếu hd-ttlt18-gdqp-an-2015 — Thông tư liên tịch 18/2015/TTLT-BGDĐT-BLĐTBXH (GDQP&AN)

- Nguồn: PDF 6 trang **có lớp chữ** (bản Công báo số 1003+1004 ngày 25/9/2015) lưu trên ctt.hust.edu.vn:
  https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_QDQC/Hoctap/01_1%202015%20TT%20Lien%20tich_QD%20danh%20gia%20QP-AN.pdf; SHA-256 `1cd393d2d2e2f5e2b545c2c8baafe927def94f909759fb275cf2fcdb3be03918`.
- Dẫn từ sổ tay CTSV (https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung, DocumentID 68), mục 15: "Quy định về việc miễn học các học phần Giáo dục Quốc phòng - An ninh
  đối với sinh viên tàn tật hoặc bị giới hạn vận động, sinh viên đã tham gia nghĩa vụ quân sự...(quy định tại Điều 4): Xem tại đây."
  `scripts/fetch_hust_sources.py` kiểm tra link có trên trang đó (`linked_from.html`).
- Văn bản **nhà nước** (Bộ GD&ĐT, Bộ LĐTBXH), không phải văn bản riêng của HUST; số 18/2015/TTLT-BGDĐT-BLĐTBXH, ngày 08/9/2015,
  hiệu lực từ 23/10/2015 (Điều 14). `validity: chua_xac_nhan_hieu_luc`: chưa đối chiếu văn bản nhà nước mới hơn có thay thế hay không.
- Đã so: Điều 1–15 lấy từ lớp chữ PDF (pdfplumber), `repair_vietnamese` không phải sửa chỗ nào; bỏ dòng đầu trang "CÔNG BÁO/Số 1003 + 1004/…",
  phần căn cứ và chữ ký. Assert trong importer: người nước ngoài được miễn học; miễn học/thi học phần khi đạt từ 5 điểm (thang 10);
  miễn thực hành kỹ năng quân sự khi đã hoàn thành nghĩa vụ quân sự, công an nhân dân; tạm hoãn khi mang thai/nghỉ thai sản; hiệu lực 23/10/2015;
  lớp lý thuyết không quá 150 người.
- Văn bản không có điều riêng về "học bù"; khoản 5 Điều 4: hết thời gian tạm hoãn, cơ sở giáo dục bố trí vào học các lớp phù hợp để hoàn thành chương trình.
- Ngày 14/11/2026.

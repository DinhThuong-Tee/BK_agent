# Đối chiếu hd-nganh-truong-khoa-2026 — Ngành nào thuộc trường/khoa nào

- Không tải nguồn mới. Bảng ghép từ hai nguồn đã có trong kho, bằng `scripts/importers/import_hd-nganh-truong-khoa-2026.py`:
  - đơn vị của từng chương trình: bài sổ tay CTSV "Lịch nộp hồ sơ nhập học 25 - 28/8/2026" (`tb-lich-nop-ho-so-nhap-hoc-2026`, https://ctsv.hust.edu.vn/so-tay-sv/43/lich-nop-ho-so-nhap-hoc-25-28-8-2026); importer kiểm SHA-256 của `source.html` theo `meta.json` của nguồn đó, rồi đọc các dòng "Trường/Khoa … (chương trình …)" của `extracted.txt` (chuẩn hóa NFC vì một dòng ở dạng tổ hợp dấu);
  - tên chương trình: bảng danh mục tuyển sinh 2026 (`hd-danh-muc-ctdt-2026`) trong `data/corpus_updates`.
- Assert: mỗi mã xuất hiện đúng một lần trong lịch; tập mã trong lịch trùng đúng 68 mã của danh mục (không thiếu, không thừa).
- Kết quả: 10 đơn vị — Trường CNTT&TT 7, Khoa Ngoại ngữ 4, Khoa Toán – Tin 4, Trường Cơ khí 12, Trường Kinh tế 7, Trường Điện – Điện tử 12, Trường Vật liệu 6, Trường Hóa & Khoa học sự sống 10, Khoa Khoa học và Công nghệ Giáo dục 3, Khoa Vật lý kỹ thuật 3.
- Biên tập: "Trường CNTT&TT" ghi thêm tên đầy đủ "(Công nghệ Thông tin và Truyền thông)". Trang sem.hust.edu.vn từ chối tải bằng script (HTTP 406) nên không đối chiếu thêm với trang Trường Kinh tế.

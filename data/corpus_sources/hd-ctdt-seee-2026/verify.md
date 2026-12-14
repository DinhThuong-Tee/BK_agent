# Đối chiếu hd-ctdt-seee-2026 — Chương trình đào tạo đại học của Trường Điện - Điện tử

- Nguồn: 14 trang chương trình `https://seee.hust.edu.vn/vi/dao-tao/<mã>/` và 4 trang khoa `/vi/gioi-thieu/don-vi/<khoa>/`, tải bằng `scripts/fetch_seee_ctdt.py` ngày 2026-11-24; `files/*.html` (gitignored), SHA-256 từng trang trong `meta.json` (importer assert khớp).
- Trường không đăng PDF quyển chương trình; trang chương trình là nguồn duy nhất (khảo sát ~200 trang, 2026-11-24).
- Đã so: importer đọc trực tiếp markup trang: phần đầu (mã, tên, mô tả, kiểm định, năm bắt đầu, thời gian, tín chỉ, phiên bản), chuẩn đầu ra (chỉ câu tiếng Việt, câu tiếng Anh đi kèm trên trang không chép), bảng học phần theo khối/mô đun (mã, tên, tên tiếng Anh, khối lượng). Học kỳ chuẩn = các ô có class `g on` (ô tô màu, trang ghi "ô tô màu là kỳ học"). Mọi con số trong mục được assert có trên trang.
- Khoa quản lý: theo link chương trình trên trang từng khoa; ET1 và ET-TN được cả Khoa Điện tử và Khoa Kỹ thuật truyền thông liệt kê, ghi cả hai.
- "—": cột Học kỳ chuẩn = trang không tô ô nào; cột Khối lượng = trang không ghi; chú giải dưới mỗi bảng.
- Chữ lạ giữ nguyên như trang (vd. "(tự chọn) 2)" ở khối Kiến thức bổ trợ, dòng Giáo dục thể chất). EE-TN chỉ có trang tổng quan, không có bảng học phần.
- Không nhập khối "Giáo dục Quốc phòng – An ninh" và "Giáo dục thể chất": giống nhau ở mọi chương trình và có quy định riêng trong kho (gdqp-1, gdqp-3 bị đẩy khỏi top 5 khi nhập).

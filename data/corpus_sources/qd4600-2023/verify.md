# Đối chiếu qd4600-2023 — Quy chế đào tạo 2023 (đã được thay thế)

- Nguồn: `source.pdf` (32 trang, PDF text, không ký số), SHA-256 `1efe27c7f62e09cb00128eccdb8aefabd0b90779786d9e7892141652e29f14d7`, trên `ctt.hust.edu.vn`;
  được sổ tay CTSV (trang 68) dẫn là "(Cũ) Qui chế đào tạo ban hành năm 2023".
- Trang bìa: "Ban hành kèm theo Quyết định số 4600/QĐ–ĐHBK ngày 09 tháng 6 năm 2023". QĐ 5445/QĐ-ĐHBK Điều 48 khoản 1
  cũng ghi "Quyết định số 4600/QĐ-ĐHBK ngày 09 tháng 6 năm 2023". (Văn bản ngoại ngữ K68 năm 2024 ghi "ngày 19 tháng 06 năm 2023"
  — không dùng; lấy ngày in trên chính văn bản.)
- Hiệu lực: Điều 47 — áp dụng từ năm học 2023-2024. QĐ 5445 Điều 48 khoản 1 thay thế Quy chế này từ HK1 2025-2026
  → mọi mục `validity: khoa_cu`, tiêu đề mục ghi "đã được thay thế".
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_qd4600-2023.py`.

## Cấu trúc và văn bản

- Trang 1–3 là mục lục (không nhập). Quy chế Chương I–VI, **Điều 1–47 liên tục** (assert).
- Thân văn bản cỡ chữ 13; 6 chú thích cuối trang (trang 4–5) cỡ 8,5/10, số mũ cỡ 6,5 — tách theo cỡ chữ, đặt cuối Điều
  trích dẫn ("Chú thích của văn bản"): (1)–(3) ở Điều 1, (4)–(6) ở Điều 2. Đã so với ảnh trang 5.
- Lớp text có dấu tiếng Việt đúng: `repair_vietnamese` không đổi ký tự nào (assert).
- Giữ nguyên lỗi đánh số của bản gốc: Điều 46 có hai khoản "2."; "b = 0.00" (dấu chấm) trong bảng quy đổi.

## Bảng (7 bảng, 101 ô, so với `pages/page-5,8,12,13,23.png`: khớp)

| Điều | Trang PDF | Bảng | Ô |
|---|---|---|---|
| 2 khoản 5 | 5 | Thời gian, khối lượng học tập chuẩn (ô gộp "Thạc sĩ", "Tiến sĩ" được lặp ở mỗi dòng) | 24 |
| 5 | 8 | Số lần vắng mặt → điểm cộng/trừ quá trình | 8 |
| 5 khoản 6 | 8 | Thang 10 → điểm chữ → điểm số | 27 |
| 12 khoản 5 | 12 | Số TCTL → trình độ năm học | 10 |
| 12 khoản 6 | 12 | GPA/CPA → xếp loại học lực | 12 |
| 12 khoản 7 | 13 | Quy đổi thang 4 → thang 10 (a, b) | 12 |
| 33 khoản 2 | 23 | CPA → hạng tốt nghiệp thạc sĩ | 8 |

Các bảng gốc nằm ngang (nhãn ở cột đầu) được xoay thành bảng dọc; chỉ đổi bố cục, không đổi giá trị. Không có ô trống.

## Quyết định không đưa vào chỉ mục (14/11/2026)

- QĐ 5445 Điều 48 khoản 1–2: Quy chế 2025 thay thế QĐ 4600 và áp dụng **cho tất cả các khóa** từ HK1 2025-2026; các ngoại lệ
  trong khoản 2 chỉ dời mốc áp dụng một số khoản của chính QĐ 5445, không giữ QĐ 4600 cho khóa nào. Không còn khóa nào học theo QĐ 4600.
- Khi thử đưa vào `input/`, các Điều gần trùng chữ của QĐ 4600 (Điều 21, 27) đẩy QĐ 5445 Điều 10 ra khỏi top-5 của câu kiểm tra
  `real-1` (đăng ký tối thiểu/tối đa tín chỉ). Văn bản đã thay thế cạnh tranh với văn bản hiện hành và sẽ tạo thực thể trùng trong đồ thị.
- Vì vậy importer ghi ra `data/corpus_review/qd4600-2023/` (không index); requirement `training-2023` = `not_applicable` kèm lý do.
  Muốn index để trả lời câu hỏi lịch sử: chạy importer với `--index` và kiểm tra lại cổng độ phủ.

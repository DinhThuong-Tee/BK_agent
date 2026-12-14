# Đối chiếu hd-ren-luyen-2026 — Quy định đánh giá kết quả rèn luyện 2026

- Nguồn: `source.pdf` (10 trang, PDF text, ký số), SHA-256 `2fe2f784ac153b7fa5f4c2a53d7902e4b79aa49bca4bacdead8d9377530355fb`.
- Link Google Drive `1WerKESynsFT2xEDXaMv4XvXI1EdylzAi` nằm trực tiếp trong trang
  https://ctsv.hust.edu.vn/so-tay-sv/96/huong-dan-to-chuc-danh-gia-ket-qua-ren-luyen (`linked_from.html`).
- PDF để trống số quyết định ("Số: /QĐ-ĐHBK … năm 2026"). Mọi chữ ký số trên trang 1 đều ngày **08/09/2026** → `issued_on: 2026-09-08`.
- Kiểm tra ngày 14/11/2026 bằng `scripts/importers/import_hd-ren-luyen-2026.py`.

## Cấu trúc

- Quyết định ban hành Điều 1–3 (trang 1); Quy định **Điều 1–15 liên tục** (trang 2–7); Phụ lục 1 "Khung đánh giá kết quả
  rèn luyện sinh viên" (trang 8–10).
- Điều 15: các quy định trước đây về tổ chức đánh giá kết quả rèn luyện hết hiệu lực.

## Bảng

- Điều 3 (trang 3): bảng xếp loại 5 dòng × 3 cột = 15 ô, khớp `pages/page-3.png`; được đặt đúng vị trí trong khoản 2.
- Phụ lục 1 (trang 8–10, `pages/page-8.png` … `page-10.png`): 77 dòng = dòng "I. Tiêu chí điểm cộng (tối đa 100 điểm)"
  + 5 tiêu chí TC1–TC5 + 13 nhóm tiêu chí con + 58 tiêu chí lá; cộng dòng "Tổng điểm cộng tối đa 100". Mỗi dòng 4 cột;
  đã so **từng ô** (77 × 4 = 308 ô) với ảnh: khớp.
- Điểm tối đa TC: 25 + 20 + 20 + 15 + 20 = 100 (assert). 58 tiêu chí lá đều có Minh chứng `MC` hoặc `*` và điểm số (assert).
- Ô trống trong PDF chỉ ở dòng nhóm (TC, x.y): cột Minh chứng của TC và cả hai cột của nhóm x.y → ghi `—`, giải thích ngay
  trên mỗi bảng. Không có ô gộp.
- Ghi nguyên văn các mức tối đa nhóm, kể cả chỗ PDF ghi "(12 điểm)" không có chữ "tối đa" ở 4.1.
- Ô mẫu có assert/unittest: TC1 25, TC2 20, TC3 20, TC4 15, TC5 20; 1.1.3 MC 4; 2.1.5 MC 6; 2.3.1 * 6; 2.3.3 MC 6 (TOEIC 600);
  3.1.3 MC 4; 3.2.4 MC 6 (hiến máu); 3.3.1 MC 4; 4.1.3 MC 4; 5.1.2 MC 4; 5.3.1 MC 15; 5.3.2 MC 12; 5.3.7 * 6; 5.3.8 * 4.

## Sửa dấu tiếng Việt trong lớp text PDF

Font của PDF tách dấu thanh khỏi nguyên âm ở 89 chỗ: dấu đứng sau phụ âm cuối ("luyêṇ"), sau nguyên âm khác ("hôị"),
sau dấu cách ("bô ̣quản", 7 chỗ), sau dấu câu ("nghê,̣", 2 chỗ), hoặc kèm một dấu cách thừa ("đôṇ g", "luyêṇ .", 12 chỗ).
`scripts/importers/_vn_pdf.py::repair_vietnamese` đặt lại dấu lên nguyên âm mũ/móc của cùng âm tiết. Kiểm chứng:

1. Bất biến: tập ký tự (NFD, bỏ khoảng trắng) trước và sau sửa **giống hệt** — chỉ đổi vị trí dấu và bỏ dấu cách thừa.
2. Không còn dấu thanh rời hoặc phụ âm mang dấu (ṇ, ṭ, ṃ …) trong kết quả.
3. Mọi từ chỉ xuất hiện sau khi sửa đều đã có trong kho `input/` (duy nhất "lệ").
4. Đã so trực tiếp với ảnh `page-6.png` (Điều 9–11, nhiều chỗ sửa nhất: "hoạt động", "hoặc", "Hội đồng", "rèn luyện",
   "đại diện") và ảnh trang 8–10 cho các ô bảng đã sửa: khớp.

60 âm tiết sửa trong văn bản trang 1–7: luyêṇ→luyện ×11; đôṇg→động ×8; luâṭ→luật ×5; hôị→hội ×5; diêṇ→diện ×4;
nhiêṃ→nhiệm ×4; nhâṇ→nhận ×3; thuôc̣→thuộc ×3; Hôị→Hội ×3; hoăc̣→hoặc ×2; nôị→nội ×2; tôị→tội ×2; lâp̣→lập; viêc̣→việc;
kiêṇ→kiện; hiêṇ→hiện; hiêụ→hiệu; nguyêṇ→nguyện; tôc̣→tộc; tâp̣→tập. Các ô bảng Phụ lục 1 được sửa cùng cách
(ví dụ "pháp luâṭ", "tê ̣nạn xã hôị", "cán bô ̣lớp").

## Thay thế ghi chú cũ

- Ghi chú tham khảo S034 (`minh_chung_ren_luyen_va_xu_ly_khieu_nai.md`), mục "6. Một số nhóm hoạt động trong hướng dẫn đánh giá
  rèn luyện 2026" → `superseded`: Phụ lục 1 nêu đầy đủ tiêu chí, minh chứng và điểm. Các mục hướng dẫn thao tác (lưu minh
  chứng, kiểm tra trước khi khiếu nại) được giữ.
- Không mâu thuẫn về số liệu: ghi chú cũ không nêu mức điểm cụ thể.

# Kiểm tra tự động nguồn → bản clean

Sinh bởi `scripts/audit_corpus_sources.py` (chỉ đọc). "Câu khớp" = tỉ lệ câu dài ≥ 40 ký tự trong bản clean (ngoài bảng, tiêu đề, dòng ngữ cảnh) mà 80 ký tự đầu xuất hiện nguyên văn (bỏ dấu câu, chữ thường) trong văn bản nguồn hoặc bản OCR đã soát. Tỉ lệ thấp không nhất thiết là sai: câu bị nối qua trang, chú thích được biên tập, hoặc nguồn HTML có định dạng khác.

"Số khớp" = số (con số, ngày, mã) xuất hiện trong bản clean (ngoài tiêu đề, dòng ngữ cảnh) cũng có trong nguồn; cột cuối liệt kê vài số không tìm thấy để soát tay.

| source_id | sha256 | clean | review | thiếu metadata | mục | câu khớp | số khớp | so với | verify.md | số không thấy trong nguồn |
|---|---|---|---|---|---|---|---|---|---|---|
| hd-ban-sao-bang-tn-bv43-2026 | khớp | 0 | 1 | — | 1 | 3/6 (50%) | 4/6 | extracted.txt | có | 2026, 35517/35518 |
| hd-bao-hiem-than-the-k71-2026 | khớp | 1 | 0 | — | 2 | 12/13 (92%) | 16/16 | extracted.txt | có | — |
| hd-bhyt-2026 | khớp | 1 | 0 | — | 3 | 29/29 (100%) | 41/41 | extracted.txt | có | — |
| hd-bhyt-k71-2026 | khớp | 1 | 0 | — | 2 | 15/15 (100%) | 11/11 | extracted.txt | có | — |
| hd-bieu-mau-datn-tn-bv95-2026 | khớp | 1 | 0 | — | 1 | 0/3 (0%) | 2/11 | extracted.txt | có | 03, 08, 18052021, 20, 2026, 4, 6, 83 |
| hd-bieu-mau-hoc-tap-bv77-2026 | khớp | 1 | 0 | — | 1 | 0/3 (0%) | 0/9 | extracted.txt | có | 2, 20, 2026, 3, 4, 5, 69, 7 |
| hd-bieu-mau-nghi-hoc-bv96-2026 | khớp | 1 | 0 | — | 1 | 0/3 (0%) | 7/9 | extracted.txt | có | 2026, 69 |
| hd-canh-giac-lua-dao-2026 | khớp | 1 | 0 | — | 1 | 54/54 (100%) | 5/5 | extracted.txt | có | — |
| hd-cap-giay-to-sv-2026 | khớp | 1 | 0 | — | 1 | 14/14 (100%) | 12/12 | extracted.txt | có | — |
| hd-chuyen-truong-du-hoc-sinh-bv35798-2026 | khớp | 1 | 0 | — | 1 | 16/19 (84%) | 5/6 | extracted.txt | có | 2026 |
| hd-cong-nhan-hp-kscs-2025 | khớp | 1 | 0 | — | 5 | 12/33 (36%) | 9/9 | extracted.txt | có | — |
| hd-cong-thong-tin-sv-2026 | khớp | 1 | 0 | — | 3 | 27/31 (87%) | 13/27 | extracted.txt | có | 1,0, 1,49, 1,5, 1,99, 2,0, 2,49, 2,5, 2025 |
| hd-ctdt-hoc-phan-soict-2026 | khớp | 1 | 0 | — | 235 | 1410/2519 (55%) | 171/176 | extracted.txt | có | 11112025, 2025.03.28, 2025.03.30, 20251230, 2026 |
| hd-datn-soict-2025 | khớp | 1 | 0 | — | 3 | 0/8 (0%) | 4/5 | extracted.txt | có | 30/11/2025 |
| hd-de-cuong-hoc-phan-fami-2025 | khớp | 1 | 0 | — | 110 | 284/474 (59%) | 88/90 | extracted.txt | có | 2025.1, 20251 |
| hd-di-chuyen-nvqs-2025 | khớp | 1 | 0 | — | 1 | 11/11 (100%) | 4/4 | extracted.txt | có | — |
| hd-dinh-chinh-diem-thi-bv44-2026 | khớp | 1 | 0 | — | 3 | 13/20 (65%) | 6/8 | extracted.txt | có | 20, 2026 |
| hd-email-sinh-vien-2025 | khớp | 1 | 0 | — | 1 | 16/17 (94%) | 7/7 | extracted.txt | có | — |
| hd-gui-xe-the-sv-2025 | khớp | 1 | 0 | — | 1 | 10/13 (76%) | 20/23 | extracted.txt | có | 102, 15/9/2025, 2026 |
| hd-ho-tro-sv-khuyet-tat-2026 | khớp | 1 | 0 | — | 1 | 9/12 (75%) | 5/6 | extracted.txt | có | 62 |
| hd-hoc-ba-2026 | khớp | 1 | 0 | — | 1 | 25/25 (100%) | 6/6 | extracted.txt | có | — |
| hd-hoc-bong-kkht-2023 | khớp | 1 | 0 | — | 9 | 37/40 (92%) | 28/29 | extracted.txt | có | 18/07/2023 |
| hd-hoc-bong-tdn-2026 | khớp | 3 | 0 | — | 18 | 120/124 (96%) | 63/64 | extracted.txt | có | 02/10/2026 |
| hd-hoc-kscs-180tc-bv41372-2026 | khớp | 1 | 0 | — | 7 | 28/28 (100%) | 7/7 | extracted.txt | có | — |
| hd-kham-benh-tram-y-te-2026 | khớp | 1 | 0 | — | 1 | 5/5 (100%) | 7/7 | extracted.txt | có | — |
| hd-khung-ke-hoach-nam-hoc-2026 | khớp | 2 | 0 | — | 9 | 4/16 (25%) | 199/199 | extracted.txt | có | — |
| hd-khung-ky-luat-2026 | khớp | 1 | 0 | — | 7 | 12/29 (41%) | 23/23 | extracted.txt | có | — |
| hd-kiem-tra-dieu-kien-tn-bv3179-2026 | khớp | 1 | 0 | — | 1 | 9/11 (81%) | 3/4 | extracted.txt | có | 2026 |
| hd-ktx-nha-tro-2026 | khớp | 1 | 0 | — | 2 | 18/20 (90%) | 12/14 | extracted.txt | có | 09/8/2026, 71 |
| hd-lam-the-sv-2024 | khớp | 1 | 0 | — | 1 | 5/5 (100%) | 5/5 | extracted.txt | có | — |
| hd-le-tot-nghiep-thang-9-2026 | khớp | 1 | 0 | — | 1 | 22/23 (95%) | 21/21 | extracted.txt | có | — |
| hd-lien-he-don-vi-2026 | khớp | 1 | 0 | — | 3 | 26/26 (100%) | 14/14 | extracted.txt | có | — |
| hd-luu-hoc-sinh-2025 | khớp | 1 | 0 | — | 19 | 106/112 (94%) | 34/35 | extracted.txt | có | 07/10/2025 |
| hd-luu-y-dang-ky-datn-bv38038-2026 | khớp | 2 | 0 | — | 13 | 27/66 (40%) | 96/96 | bản OCR đã soát | có | — |
| hd-mau-don-ban-sao-van-bang-2026 | khớp | 1 | 0 | — | 3 | 18/22 (81%) | 12/14 | extracted.txt | có | 2026, 38 |
| hd-mien-giam-hoc-phi-2025 | khớp | 1 | 0 | — | 28 | 119/130 (91%) | 112/113 | extracted.txt | có | 06/10/2025 |
| hd-ngoaingu-2026 | khớp | 1 | 0 | — | 2 | 0/7 (0%) | 10/10 | extracted.txt | có | — |
| hd-ngoaingu-k68-2024 | khớp | 1 | 0 | — | 33 | 117/122 (95%) | 276/277 | extracted.txt | có | 08/03/2024 |
| hd-ngoaingu-k71-2026 | khớp | 1 | 0 | — | 31 | 104/111 (93%) | 229/229 | extracted.txt | có | — |
| hd-nhan-bang-mat-bang-bv35517-2026 | khớp | 0 | 1 | — | 2 | 5/10 (50%) | 5/9 | extracted.txt | có | 2026, 35518, 42, 50 |
| hd-nhan-bang-mat-bang-bv35518-2026 | khớp | 0 | 1 | — | 2 | 6/11 (54%) | 7/11 | extracted.txt | có | 2026, 35517, 42, 50 |
| hd-nhan-bang-tn-bv42-2026 | khớp | 0 | 1 | — | 1 | 3/5 (60%) | 7/9 | extracted.txt | có | 2026, 35517/35518 |
| hd-notebooklm-hoc-tap-2026 | khớp | 1 | 0 | — | 1 | 7/8 (87%) | 0/1 | extracted.txt | có | 68 |
| hd-quy-dinh-clb-2023 | khớp | 1 | 0 | — | 22 | 113/116 (97%) | 29/31 | extracted.txt | có | 25, 26/07/2023 |
| hd-quy-dinh-thi-ta-dau-vao-k71-2026 | khớp | 1 | 0 | — | 1 | 21/21 (100%) | 13/13 | extracted.txt | có | — |
| hd-ren-luyen-2026 | khớp | 1 | 0 | — | 24 | 92/126 (73%) | 106/106 | extracted.txt | có | — |
| hd-tai-lieu-hoc-tap-2026 | khớp | 1 | 0 | — | 1 | 5/5 (100%) | 7/7 | extracted.txt | có | — |
| hd-thanh-toan-ra-truong-2026 | khớp | 1 | 0 | — | 1 | 19/19 (100%) | 12/12 | extracted.txt | có | — |
| hd-the-gui-xe-xe-buyt-2026 | khớp | 1 | 0 | — | 3 | 27/29 (93%) | 29/31 | extracted.txt | có | 101, 15/9/2025 |
| hd-thu-bao-ctt-dao-tao-bv16149-2026 | khớp | 1 | 0 | — | 1 | 7/8 (87%) | 0/1 | extracted.txt | có | 2026 |
| hd-thu-tuc-ban-dao-tao-2026 | khớp | 1 | 0 | — | 19 | 14/68 (20%) | 59/60 | extracted.txt | có | 17/10/2026 |
| hd-thuvien-2026 | khớp | 1 | 0 | — | 3 | 0/7 (0%) | 10/12 | extracted.txt | có | 2022, 60 |
| hd-tim-thuc-tap-viec-lam-2026 | khớp | 1 | 0 | — | 2 | 32/32 (100%) | 6/6 | extracted.txt | có | — |
| hd-tra-ho-so-ra-truong-2026 | khớp | 1 | 0 | — | 1 | 12/12 (100%) | 14/14 | extracted.txt | có | — |
| hd-ttlt18-gdqp-an-2015 | khớp | 1 | 0 | — | 15 | 58/59 (98%) | 21/21 | extracted.txt | có | — |
| hd-tu-van-tam-ly-2026 | khớp | 1 | 0 | — | 2 | 18/18 (100%) | 12/12 | extracted.txt | có | — |
| hd-xet-tuyen-tai-nang-k71-2026 | khớp | 1 | 0 | — | 7 | 53/55 (96%) | 27/27 | extracted.txt | có | — |
| qd10370-2026 | khớp | 11 | 0 | — | 54 | 394/398 (98%) | 128/130 | extracted.txt | có | 10370, 23/8/2026 |
| qd10728-2025 | khớp | 1 | 0 | — | 8 | 43/48 (89%) | 133/134 | extracted.txt | có | 10728 |
| qd119-2021 | khớp | 1 | 1 | — | 10 | 45/46 (97%) | 27/27 | bản OCR đã soát | có | — |
| qd12006-2026 | khớp | 2 | 0 | — | 16 | 5/29 (17%) | 62/62 | extracted.txt | có | — |
| qd12333-2025 | khớp | 1 | 0 | — | 16 | 162/162 (100%) | 27/27 | extracted.txt | có | — |
| qd1515-2021 | khớp | 1 | 0 | — | 14 | 97/98 (98%) | 36/36 | bản OCR đã soát | có | — |
| qd1791-2021 | khớp | 1 | 0 | — | 15 | 141/146 (96%) | 32/32 | bản OCR đã soát | có | — |
| qd1933-2021 | khớp | 1 | 0 | — | 11 | 59/62 (95%) | 56/56 | bản OCR đã soát | có | — |
| qd3258-2022 | khớp | 0 | 0 | — | 0 | — | — | extracted.txt | có | — |
| qd4600-2023 | khớp | 0 | 10 | — | 47 | 441/447 (98%) | 233/233 | extracted.txt | có | — |
| qd5445-2025 | khớp | 10 | 0 | — | 48 | 460/462 (99%) | 213/213 | extracted.txt | có | — |
| qd5743-2022 | khớp | 1 | 1 | — | 4 | 8/14 (57%) | 25/27 | extracted.txt | có | 15/1/2023, 40291 |
| qd5902-2023 | khớp | 1 | 0 | — | 3 | 7/9 (77%) | 19/22 | bản OCR đã soát | có | 12006, 2026, 2027 |
| qd5980-2023 | khớp | 1 | 0 | — | 8 | 52/53 (98%) | 30/30 | bản OCR đã soát | có | — |
| qd6100-2023 | khớp | 1 | 0 | — | 6 | 30/31 (96%) | 25/25 | bản OCR đã soát | có | — |
| qd6126-2023 | khớp | 1 | 0 | — | 16 | 53/55 (96%) | 33/33 | bản OCR đã soát | có | — |
| qd7323-2023 | khớp | 1 | 0 | — | 7 | 26/31 (83%) | 63/63 | bản OCR đã soát | có | — |
| qd7737-2024 | khớp | 1 | 0 | — | 2 | 46/48 (95%) | 21/21 | extracted.txt | có | — |
| tb-dangky-20262 | khớp | 1 | 0 | — | 2 | 0/8 (0%) | 8/9 | extracted.txt | có | 22/10/2026 |
| tb-danh-gia-gdqp-2023 | khớp | 1 | 0 | — | 1 | 3/3 (100%) | 3/3 | extracted.txt | có | — |
| tb-deo-the-sv-bv40325-2026 | khớp | 1 | 0 | — | 1 | 9/11 (81%) | 7/8 | extracted.txt | có | 2026 |
| tb-hoc-bong-tdn-20261-bv51636-2026 | khớp | 1 | 0 | — | 3 | 27/34 (79%) | 23/23 | extracted.txt | có | — |
| tb-hocphi-20261 | khớp | 1 | 0 | — | 3 | 0/5 (0%) | 4/5 | extracted.txt | có | 25/10/2026 |
| tb-khung-gio-len-lop-bv33321-2026 | khớp | 1 | 0 | — | 1 | 1/4 (25%) | 30/31 | extracted.txt | có | 2026 |
| tb-tra-cuu-diem-ky-moi-nhat-bv34476-2026 | khớp | 1 | 0 | — | 1 | 4/7 (57%) | 0/1 | extracted.txt | có | 2026 |
| tb-xet-tuyen-tai-nang-k71-2026 | khớp | 1 | 0 | — | 8 | 31/31 (100%) | 46/46 | extracted.txt | có | — |

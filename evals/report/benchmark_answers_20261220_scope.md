# Benchmark câu trả lời (2026-12-20 02:59)

98 câu (real, holdout). Mô hình trả lời: `deepseek-v4.1-flash`. Giám khảo: `openai/gpt-6.3-astra`, `claude-opus-5.5`. Index GraphRAG: `output/` (stats.json sửa ngày 2026-11-27); GraphRAG global không chạy. Câu “không có đáp án” có thể đã lỗi thời vì corpus đã lớn thêm.

## Giám khảo `openai/gpt-6.3-astra`

Chấm được 98 câu ở mọi phương pháp, trong đó 89 câu có đáp án (độ chính xác chỉ tính trên các câu này).

| Phương pháp | Đúng đủ (2) | Chấp nhận được (≥1) | Điểm TB | Từ chối đúng | Từ chối nhầm | P50 ms | P95 ms | Token vào/ra | Không trả lời |
|---|---|---|---|---|---|---|---|---|---|
| app | 0.562 [0.46–0.66] | 0.955 [0.91–0.99] | 0.758 [0.70–0.81] | 1.000 [1.00–1.00] (n=9) | 0.045 [0.01–0.09] | 6026 | 13626 | 1,009,133/47,816 | 0 |
| norag | 0.011 [0.00–0.03] | 0.416 [0.31–0.53] | 0.213 [0.16–0.27] | 1.000 [1.00–1.00] (n=9) | 0.584 [0.48–0.69] | 4082 | 6673 | 185,840/29,028 | 0 |
| graph_local | 0.562 [0.46–0.66] | 0.876 [0.81–0.93] | 0.719 [0.65–0.79] | 1.000 [1.00–1.00] (n=9) | 0.045 [0.01–0.09] | 37419 | 65760 | — | 0 |

Trích dẫn của app (đoạn mà giám khảo xác định câu trả lời dựa vào, so với acceptable_sources):

| Precision | Recall | F1 | Trung thành với đoạn trích |
|---|---|---|---|
| 0.386 [0.33–0.44] | 0.657 [0.58–0.73] | 0.456 [0.40–0.51] | 0.480 [0.39–0.57] |

Tính theo từng ý: 1744/1829 ý có căn cứ (95.4%).

Tỉ lệ đúng đủ theo loại câu hỏi:

| Loại | Số câu | app | norag | graph_local |
|---|---|---|---|---|
| bao_luu | 3 | 0.00 | 0.00 | 0.33 |
| bhyt | 4 | 0.75 | 0.00 | 0.75 |
| canh_bao | 4 | 0.75 | 0.00 | 0.50 |
| chuong_trinh | 5 | 0.40 | 0.00 | 0.60 |
| diem | 2 | 0.50 | 0.00 | 0.50 |
| he_thong_so | 2 | 0.50 | 0.00 | 1.00 |
| ho_so | 7 | 0.57 | 0.00 | 0.43 |
| hoc_bong | 3 | 0.33 | 0.00 | 0.33 |
| hoc_phi | 5 | 1.00 | 0.00 | 1.00 |
| hoc_vu | 8 | 0.38 | 0.00 | 0.50 |
| ky_luat | 3 | 0.67 | 0.00 | 0.67 |
| ngoai_ngu | 8 | 0.62 | 0.00 | 0.62 |
| ngoai_ngu_clarify | 4 | 0.50 | 0.25 | 0.25 |
| ngoai_ngu_control | 4 | 0.75 | 0.00 | 1.00 |
| nha_o | 2 | 0.50 | 0.00 | 0.00 |
| phuc_khao | 4 | 0.75 | 0.00 | 0.75 |
| ren_luyen | 5 | 0.40 | 0.00 | 0.40 |
| tan_sinh_vien | 5 | 0.60 | 0.00 | 0.40 |
| thu_vien | 1 | 0.00 | 0.00 | 0.00 |
| thuc_tap | 4 | 0.75 | 0.00 | 0.75 |
| tot_nghiep | 6 | 0.50 | 0.00 | 0.50 |

McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|
| app | norag | 49 | 0 | 0.0000 | 0.0000 |
| app | graph_local | 15 | 15 | 1.0000 | 1.0000 |
| norag | graph_local | 1 | 50 | 0.0000 | 0.0000 |

Token của giám khảo này: 643,168 vào / 16,329 ra.

## Giám khảo `claude-opus-5.5`

Chấm được 98 câu ở mọi phương pháp, trong đó 89 câu có đáp án (độ chính xác chỉ tính trên các câu này).

| Phương pháp | Đúng đủ (2) | Chấp nhận được (≥1) | Điểm TB | Từ chối đúng | Từ chối nhầm | P50 ms | P95 ms | Token vào/ra | Không trả lời |
|---|---|---|---|---|---|---|---|---|---|
| app | 0.787 [0.70–0.87] | 0.978 [0.94–1.00] | 0.882 [0.83–0.93] | 1.000 [1.00–1.00] (n=9) | 0.022 [0.00–0.06] | 6026 | 13626 | 1,009,133/47,816 | 0 |
| norag | 0.067 [0.02–0.12] | 0.427 [0.33–0.53] | 0.247 [0.19–0.31] | 1.000 [1.00–1.00] (n=9) | 0.596 [0.49–0.70] | 4082 | 6673 | 185,840/29,028 | 0 |
| graph_local | 0.742 [0.65–0.83] | 0.921 [0.87–0.97] | 0.831 [0.76–0.89] | 0.889 [0.67–1.00] (n=9) | 0.034 [0.00–0.08] | 37419 | 65760 | — | 0 |

Trích dẫn của app (đoạn mà giám khảo xác định câu trả lời dựa vào, so với acceptable_sources):

| Precision | Recall | F1 | Trung thành với đoạn trích |
|---|---|---|---|
| — | — | — | — |

Tỉ lệ đúng đủ theo loại câu hỏi:

| Loại | Số câu | app | norag | graph_local |
|---|---|---|---|---|
| bao_luu | 3 | 0.33 | 0.00 | 0.33 |
| bhyt | 4 | 1.00 | 0.00 | 1.00 |
| canh_bao | 4 | 0.75 | 0.00 | 0.75 |
| chuong_trinh | 5 | 0.40 | 0.00 | 0.80 |
| diem | 2 | 1.00 | 0.00 | 1.00 |
| he_thong_so | 2 | 1.00 | 0.00 | 1.00 |
| ho_so | 7 | 1.00 | 0.14 | 0.71 |
| hoc_bong | 3 | 1.00 | 0.00 | 0.67 |
| hoc_phi | 5 | 1.00 | 0.00 | 1.00 |
| hoc_vu | 8 | 0.62 | 0.00 | 0.88 |
| ky_luat | 3 | 0.67 | 0.00 | 0.67 |
| ngoai_ngu | 8 | 0.88 | 0.12 | 0.88 |
| ngoai_ngu_clarify | 4 | 1.00 | 1.00 | 0.00 |
| ngoai_ngu_control | 4 | 1.00 | 0.00 | 1.00 |
| nha_o | 2 | 1.00 | 0.00 | 0.00 |
| phuc_khao | 4 | 0.75 | 0.00 | 0.75 |
| ren_luyen | 5 | 0.60 | 0.00 | 0.80 |
| tan_sinh_vien | 5 | 0.60 | 0.00 | 0.60 |
| thu_vien | 1 | 1.00 | 0.00 | 0.00 |
| thuc_tap | 4 | 1.00 | 0.00 | 1.00 |
| tot_nghiep | 6 | 0.50 | 0.00 | 0.67 |

McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|
| app | norag | 64 | 0 | 0.0000 | 0.0000 |
| app | graph_local | 14 | 10 | 0.5413 | 0.5413 |
| norag | graph_local | 4 | 64 | 0.0000 | 0.0000 |

Token của giám khảo này: 0 vào / 0 ra.

## Mức đồng ý giữa `openai/gpt-6.3-astra` và `claude-opus-5.5`

Trên điểm 0/1/2, chỉ các câu có đáp án.

| Phương pháp | Số câu | Trùng khớp | Cohen's kappa |
|---|---|---|---|
| app | 89 | 0.753 | 0.487 |
| norag | 89 | 0.865 | 0.740 |
| graph_local | 89 | 0.764 | 0.544 |

55 lượt chấm lệch nhau, trong đó 1 lượt lệch giữa 0 và 2 (nên xem tay):

- ng004 · graph_local: 0 / 2

GraphRAG local không báo token (CLI).

# Benchmark câu trả lời (2026-12-02 16:18)

98 câu (real, holdout). Mô hình trả lời: `deepseek-v4.1-flash`. Giám khảo: `rouyea98/qwen3.8-max`, `daongocson12022004/gemini-3.8-flash-high`. Index GraphRAG: `output/` (stats.json sửa ngày 2026-11-27); GraphRAG global không chạy. Câu “không có đáp án” có thể đã lỗi thời vì corpus đã lớn thêm.

## Giám khảo `rouyea98/qwen3.8-max`

Chấm được 98 câu ở mọi phương pháp, trong đó 89 câu có đáp án (độ chính xác chỉ tính trên các câu này).

| Phương pháp | Đúng đủ (2) | Chấp nhận được (≥1) | Điểm TB | Từ chối đúng | Từ chối nhầm | P50 ms | P95 ms | Token vào/ra | Không trả lời |
|---|---|---|---|---|---|---|---|---|---|
| app | 0.742 [0.64–0.82] | 0.955 [0.91–0.99] | 0.848 [0.79–0.90] | 0.889 [0.67–1.00] (n=9) | 0.045 [0.01–0.09] | 5458 | 10449 | 780,459/39,517 | 0 |
| norag | 0.067 [0.02–0.12] | 0.404 [0.30–0.51] | 0.236 [0.17–0.30] | 1.000 [1.00–1.00] (n=9) | 0.652 [0.55–0.74] | 4082 | 6673 | 185,840/29,028 | 0 |
| graph_local | 0.685 [0.58–0.78] | 0.933 [0.88–0.98] | 0.809 [0.74–0.87] | 0.889 [0.67–1.00] (n=9) | 0.056 [0.01–0.11] | 37419 | 65760 | — | 0 |

Trích dẫn của app (đoạn mà giám khảo xác định câu trả lời dựa vào, so với acceptable_sources):

| Precision | Recall | F1 | Trung thành với đoạn trích |
|---|---|---|---|
| 0.404 [0.35–0.46] | 0.612 [0.53–0.69] | 0.453 [0.39–0.51] | 0.561 [0.46–0.66] |

Tỉ lệ đúng đủ theo loại câu hỏi:

| Loại | Số câu | app | norag | graph_local |
|---|---|---|---|---|
| bao_luu | 3 | 0.33 | 0.00 | 0.33 |
| bhyt | 4 | 1.00 | 0.00 | 0.75 |
| canh_bao | 4 | 0.75 | 0.00 | 0.50 |
| chuong_trinh | 5 | 0.40 | 0.00 | 0.80 |
| diem | 2 | 1.00 | 0.00 | 0.50 |
| he_thong_so | 2 | 1.00 | 0.00 | 1.00 |
| ho_so | 7 | 0.86 | 0.14 | 0.71 |
| hoc_bong | 3 | 0.67 | 0.00 | 0.33 |
| hoc_phi | 5 | 1.00 | 0.00 | 1.00 |
| hoc_vu | 8 | 0.62 | 0.00 | 0.62 |
| ky_luat | 3 | 0.67 | 0.33 | 0.67 |
| ngoai_ngu | 8 | 0.75 | 0.12 | 1.00 |
| ngoai_ngu_clarify | 4 | 0.75 | 0.75 | 0.25 |
| ngoai_ngu_control | 4 | 1.00 | 0.00 | 0.75 |
| nha_o | 2 | 0.50 | 0.00 | 0.00 |
| phuc_khao | 4 | 0.75 | 0.00 | 0.75 |
| ren_luyen | 5 | 0.60 | 0.00 | 0.80 |
| tan_sinh_vien | 5 | 0.60 | 0.00 | 0.80 |
| thu_vien | 1 | 1.00 | 0.00 | 0.00 |
| thuc_tap | 4 | 1.00 | 0.00 | 0.75 |
| tot_nghiep | 6 | 0.67 | 0.00 | 0.67 |

McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|
| app | norag | 61 | 1 | 0.0000 | 0.0000 |
| app | graph_local | 17 | 12 | 0.4583 | 0.4583 |
| norag | graph_local | 2 | 57 | 0.0000 | 0.0000 |

Token của giám khảo này: 556,884 vào / 415,987 ra.

## Giám khảo `daongocson12022004/gemini-3.8-flash-high`

Chấm được 98 câu ở mọi phương pháp, trong đó 89 câu có đáp án (độ chính xác chỉ tính trên các câu này).

| Phương pháp | Đúng đủ (2) | Chấp nhận được (≥1) | Điểm TB | Từ chối đúng | Từ chối nhầm | P50 ms | P95 ms | Token vào/ra | Không trả lời |
|---|---|---|---|---|---|---|---|---|---|
| app | 0.854 [0.78–0.92] | 0.978 [0.94–1.00] | 0.916 [0.87–0.96] | 0.889 [0.67–1.00] (n=9) | 0.067 [0.02–0.12] | 5458 | 10449 | 780,459/39,517 | 0 |
| norag | 0.090 [0.03–0.16] | 0.438 [0.34–0.55] | 0.264 [0.20–0.33] | 1.000 [1.00–1.00] (n=9) | 0.573 [0.47–0.67] | 4082 | 6673 | 185,840/29,028 | 0 |
| graph_local | 0.753 [0.66–0.84] | 0.921 [0.85–0.98] | 0.837 [0.78–0.89] | 0.889 [0.67–1.00] (n=9) | 0.034 [0.00–0.08] | 37419 | 65760 | — | 0 |

Trích dẫn của app (đoạn mà giám khảo xác định câu trả lời dựa vào, so với acceptable_sources):

| Precision | Recall | F1 | Trung thành với đoạn trích |
|---|---|---|---|
| 0.435 [0.38–0.49] | 0.649 [0.57–0.72] | 0.482 [0.43–0.54] | 0.755 [0.66–0.84] |

Tỉ lệ đúng đủ theo loại câu hỏi:

| Loại | Số câu | app | norag | graph_local |
|---|---|---|---|---|
| bao_luu | 3 | 0.67 | 0.00 | 0.33 |
| bhyt | 4 | 1.00 | 0.00 | 1.00 |
| canh_bao | 4 | 0.75 | 0.00 | 0.75 |
| chuong_trinh | 5 | 0.40 | 0.00 | 0.80 |
| diem | 2 | 1.00 | 0.00 | 1.00 |
| he_thong_so | 2 | 1.00 | 0.00 | 1.00 |
| ho_so | 7 | 1.00 | 0.14 | 0.57 |
| hoc_bong | 3 | 0.67 | 0.00 | 0.67 |
| hoc_phi | 5 | 1.00 | 0.00 | 1.00 |
| hoc_vu | 8 | 0.75 | 0.12 | 0.75 |
| ky_luat | 3 | 1.00 | 0.00 | 0.67 |
| ngoai_ngu | 8 | 0.88 | 0.12 | 1.00 |
| ngoai_ngu_clarify | 4 | 1.00 | 1.00 | 0.25 |
| ngoai_ngu_control | 4 | 1.00 | 0.00 | 1.00 |
| nha_o | 2 | 1.00 | 0.00 | 0.00 |
| phuc_khao | 4 | 0.75 | 0.00 | 0.75 |
| ren_luyen | 5 | 1.00 | 0.00 | 1.00 |
| tan_sinh_vien | 5 | 0.60 | 0.20 | 0.60 |
| thu_vien | 1 | 1.00 | 0.00 | 0.00 |
| thuc_tap | 4 | 1.00 | 0.00 | 1.00 |
| tot_nghiep | 6 | 0.83 | 0.00 | 0.67 |

McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|
| app | norag | 68 | 0 | 0.0000 | 0.0000 |
| app | graph_local | 16 | 7 | 0.0931 | 0.0931 |
| norag | graph_local | 3 | 62 | 0.0000 | 0.0000 |

Token của giám khảo này: 450,081 vào / 85,724 ra.

## Mức đồng ý giữa `rouyea98/qwen3.8-max` và `daongocson12022004/gemini-3.8-flash-high`

Trên điểm 0/1/2, chỉ các câu có đáp án.

| Phương pháp | Số câu | Trùng khớp | Cohen's kappa |
|---|---|---|---|
| app | 89 | 0.865 | 0.603 |
| norag | 89 | 0.921 | 0.855 |
| graph_local | 89 | 0.876 | 0.717 |

30 lượt chấm lệch nhau, trong đó 0 lượt lệch giữa 0 và 2 (nên xem tay).


GraphRAG local không báo token (CLI).

# Benchmark câu trả lời: chấm tay làm chuẩn, giám khảo Claude Sonnet 5.6

Câu trả lời lấy nguyên từ `benchmark_answers_20261220_scope.json` (98 câu real và holdout × 3 phương pháp = 294; 89 câu có đáp án, 9 câu không có). Mô hình trả lời: `deepseek-v4.1-flash`. Điểm 0/1/2 từng câu nằm trong `benchmark_answers_20261220_sonnet.json`.

## Cách chấm

- **Chuẩn so sánh:** điểm chấm tay của tác giả đồ án cả 294 câu, bản chấm mù gốc (`phieu_cham_full_A_goc.txt`).
- **Giám khảo mô hình:** một giám khảo duy nhất, Claude Sonnet 5.6, chấm trong một phiên Claude Code theo thang điểm của `JUDGE_TEMPLATE` (`scripts/benchmark_answers.py`). Giám khảo đọc câu hỏi, đáp án mẫu và câu trả lời, thứ tự đã trộn; chỉ đối chiếu nhãn phương pháp và điểm chấm tay sau khi chấm đủ 294 câu.
- Thay cho hai giám khảo của `benchmark_answers_20261220_scope.md`; báo cáo đó giữ nguyên.

Giới hạn cần biết khi đọc số:

- Không chạy lại được bằng script, và không lưu lý do từng điểm.
- Giám khảo được chọn sau khi đã có kết quả cũ. Trước khi chấm, phiên này đã thấy **tổng** số câu đúng theo người chấm và số tổng hợp của hai giám khảo cũ (không thấy điểm từng câu), nên có thể bị neo theo đó.
- Tên phương pháp được ẩn, nhưng định dạng câu trả lời có thể để lộ.
- Precision/recall/F1 trích dẫn và độ trung thành với đoạn trích **không được chấm lại**.

## Kết quả trên 89 câu có đáp án

| Phương pháp | Đúng đủ, người chấm | Đúng đủ, Sonnet 5.6 | Chấp nhận được (≥1), người / Sonnet | Điểm TB, người / Sonnet |
|---|---|---|---|---|
| app | 0.944 [0.89–0.99] | 0.798 [0.72–0.88] | 1.000 / 0.966 | 0.972 / 0.882 |
| GraphRAG local | 0.955 [0.90–0.99] | 0.742 [0.65–0.83] | 0.978 / 0.899 | 0.966 / 0.820 |
| No-RAG | 0.315 [0.22–0.42] | 0.090 [0.03–0.15] | 0.461 / 0.337 | 0.388 / 0.213 |

## Từ chối (theo Sonnet 5.6) và thời gian

| Phương pháp | Từ chối đúng (n=9) | Từ chối nhầm (n=89) | P50 ms | P95 ms |
|---|---|---|---|---|
| app | 0.889 [0.67–1.00] | 0.079 [0.02–0.13] | 6026 | 13626 |
| GraphRAG local | 0.889 [0.67–1.00] | 0.045 [0.01–0.09] | 37419 | 65760 |
| No-RAG | 1.000 [1.00–1.00] | 0.663 [0.56–0.76] | 4082 | 6673 |

Trên 9 câu không có đáp án, người chấm cho đạt: app 9, GraphRAG local 8, No-RAG 6.

## McNemar chính xác trên “đúng đủ” (p hiệu chỉnh Holm trên 3 cặp)

| Người chấm | A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|---|
| Tác giả | app | norag | 57 | 1 | <0,0001 | <0,0001 |
| Tác giả | app | graph_local | 4 | 5 | 1.000 | 1.000 |
| Tác giả | norag | graph_local | 0 | 57 | <0,0001 | <0,0001 |
| Sonnet 5.6 | app | norag | 64 | 1 | <0,0001 | <0,0001 |
| Sonnet 5.6 | app | graph_local | 13 | 8 | 0.383 | 0.383 |
| Sonnet 5.6 | norag | graph_local | 3 | 61 | <0,0001 | <0,0001 |

## Mức khớp của Sonnet 5.6 với người chấm (câu có đáp án)

| Phạm vi | Số câu | Trùng khớp | Cohen's kappa | Thấp hơn / cao hơn người | Lệch 0 với 2 |
|---|---|---|---|---|---|
| Tất cả | 267 | 0.704 | 0.447 | 71 / 8 | 16 |
| app | 89 | 0.787 | 0.101 | 17 / 2 | 1 |
| GraphRAG local | 89 | 0.775 | 0.214 | 20 / 0 | 6 |
| No-RAG | 89 | 0.551 | 0.223 | 34 / 6 | 9 |

Kappa chung có CI 95% 0.36–0.53; độ lệch trung bình -0.27 điểm. Sonnet 5.6 chấm chặt hơn người chấm.

## Tỉ lệ đúng đủ theo loại câu hỏi (người chấm / Sonnet 5.6)

| Loại | Số câu | app | GraphRAG local | No-RAG |
|---|---|---|---|---|
| bao_luu | 3 | 1.00 / 0.00 | 1.00 / 0.33 | 0.33 / 0.00 |
| bhyt | 4 | 1.00 / 1.00 | 1.00 / 1.00 | 0.25 / 0.00 |
| canh_bao | 4 | 1.00 / 0.75 | 1.00 / 0.75 | 0.00 / 0.00 |
| chuong_trinh | 5 | 0.60 / 0.40 | 1.00 / 0.60 | 0.40 / 0.00 |
| diem | 2 | 1.00 / 1.00 | 1.00 / 1.00 | 0.00 / 0.00 |
| he_thong_so | 2 | 1.00 / 1.00 | 1.00 / 1.00 | 1.00 / 0.00 |
| ho_so | 7 | 1.00 / 1.00 | 1.00 / 0.86 | 0.43 / 0.14 |
| hoc_bong | 3 | 1.00 / 1.00 | 1.00 / 0.67 | 0.33 / 0.00 |
| hoc_phi | 5 | 1.00 / 1.00 | 1.00 / 1.00 | 0.00 / 0.00 |
| hoc_vu | 8 | 1.00 / 0.75 | 1.00 / 0.75 | 0.50 / 0.12 |
| ky_luat | 3 | 1.00 / 0.67 | 1.00 / 0.67 | 0.67 / 0.00 |
| ngoai_ngu | 8 | 0.62 / 0.88 | 1.00 / 0.88 | 0.12 / 0.12 |
| ngoai_ngu_clarify | 4 | 1.00 / 1.00 | 1.00 / 0.25 | 0.50 / 1.00 |
| ngoai_ngu_control | 4 | 1.00 / 1.00 | 1.00 / 1.00 | 0.75 / 0.00 |
| nha_o | 2 | 1.00 / 1.00 | 0.50 / 0.00 | 0.00 / 0.00 |
| phuc_khao | 4 | 1.00 / 0.75 | 1.00 / 0.75 | 0.25 / 0.00 |
| ren_luyen | 5 | 1.00 / 0.60 | 1.00 / 0.60 | 0.40 / 0.00 |
| tan_sinh_vien | 5 | 1.00 / 0.40 | 1.00 / 0.80 | 0.40 / 0.20 |
| thu_vien | 1 | 1.00 / 1.00 | 0.00 / 0.00 | 0.00 / 0.00 |
| thuc_tap | 4 | 1.00 / 1.00 | 1.00 / 1.00 | 0.25 / 0.00 |
| tot_nghiep | 6 | 1.00 / 0.83 | 0.67 / 0.67 | 0.00 / 0.00 |

# Benchmark sáu phương pháp search

BM25, E5, linear (BM25 + E5 + entity graph), GraphRAG local, GraphRAG global và hybrid (linear + local). Số liệu từng câu ở `benchmark_search.json`.

## Retrieval (182 câu có nhãn, k = 6)

| Phương pháp | hit@1 | hit@3 | hit@6 | MRR | P50 ms |
|---|---|---|---|---|---|
| BM25 | 0.522 | 0.687 | 0.819 [0.76–0.87] | 0.618 | 39 |
| E5 | 0.319 | 0.440 | 0.549 [0.47–0.62] | 0.397 | 8 |
| Linear (BM25 + E5 + entity graph) | 0.434 | 0.731 | 0.857 [0.80–0.91] | 0.588 | 268 |

McNemar trên hit@6 (p hiệu chỉnh Holm): bm25 – e5: 58/9, p <0,001; bm25 – linear: 6/13, p 0.167; e5 – linear: 2/58, p <0,001.

BM25 ở đây đã tắt bước entity graph. GraphRAG local, global và hybrid không trả danh sách đoạn xếp hạng nên không có hit@k.

## Câu trả lời (98 câu; điểm tính trên 89 câu có đáp án)

| Phương pháp | Đúng đủ | Chấp nhận được (≥1) | Điểm TB | Từ chối nhầm | Từ chối đúng (n=9) | P50 / P95 (s) |
|---|---|---|---|---|---|---|
| BM25 | 0.719 [0.62–0.81] | 0.910 [0.85–0.97] | 0.815 | 0.124 | 1.000 | 4.7 / 7.4 |
| E5 | 0.742 [0.65–0.83] | 0.955 [0.91–0.99] | 0.848 | 0.101 | 1.000 | 4.5 / 5.8 |
| Linear (BM25 + E5 + entity graph) | 0.787 [0.70–0.87] | 0.966 [0.92–1.00] | 0.876 | 0.079 | 1.000 | 6.0 / 13.6 |
| GraphRAG local | 0.742 [0.65–0.84] | 0.910 [0.85–0.97] | 0.826 | 0.056 | 0.889 | 37.4 / 65.8 |
| GraphRAG global | 0.596 [0.48–0.70] | 0.921 [0.87–0.98] | 0.758 | 0.112 | 1.000 | 56.6 / 139.8 |
| Hybrid (linear + local, router chọn) | 0.787 [0.70–0.87] | 0.978 [0.94–1.00] | 0.882 | 0.067 | 1.000 | 7.3 / 31.1 |

McNemar trên “đúng đủ” (15 cặp, p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p Holm |
|---|---|---|---|---|
| bm25 | e5 | 12 | 14 | 1.0000 |
| bm25 | linear | 4 | 10 | 1.0000 |
| bm25 | local | 14 | 16 | 1.0000 |
| bm25 | global | 23 | 12 | 0.9848 |
| bm25 | hybrid | 6 | 12 | 1.0000 |
| e5 | linear | 6 | 10 | 1.0000 |
| e5 | local | 11 | 11 | 1.0000 |
| e5 | global | 25 | 12 | 0.5644 |
| e5 | hybrid | 5 | 9 | 1.0000 |
| linear | local | 12 | 8 | 1.0000 |
| linear | global | 25 | 8 | 0.0683 |
| linear | hybrid | 3 | 3 | 1.0000 |
| local | global | 21 | 8 | 0.3136 |
| local | hybrid | 9 | 13 | 1.0000 |
| global | hybrid | 9 | 26 | 0.0838 |

## So với điểm chấm tay

Điểm chấm tay chỉ có cho linear và local (cùng câu trả lời).

| Phương pháp | Đúng đủ, chấm tay | Đúng đủ, Sonnet | Trùng khớp | Cohen's kappa |
|---|---|---|---|---|
| Linear (BM25 + E5 + entity graph) | 84/89 | 70/89 | 0.775 | 0.092 |
| GraphRAG local | 85/89 | 66/89 | 0.775 | 0.214 |

## Cách đo

- Mô hình trả lời của BM25, E5, linear, hybrid: `deepseek-v4.1-flash`. BM25 và E5 đưa thẳng 6 đoạn đầu cho mô hình; linear là đường của app, có thêm bước chọn ngữ cảnh.
- Hybrid là app bật GraphRAG: router chỉ gọi local search ở 18/98 câu.
- Local search dùng `rouyea98/deepseek-flash`; global search dùng `sypham98/deepseek-flash` (người bán khác), community level 2, không chọn cộng đồng động.
- Global: 15,776 lượt gọi, 182,025,312 token vào; 35 câu có lượt map lỗi (tổng 44 lượt), vẫn giữ (câu u005 vượt ngưỡng 3%).
- Giám khảo: Claude Sonnet 5.6, 7 subagent chấm một lượt, mỗi câu hỏi có đủ 6 câu trả lời đã trộn và ẩn tên. Không chạy lại được bằng script.
- Index GraphRAG `output/` cũ hơn corpus. Câu trả lời linear và local sinh trước các phương pháp còn lại.

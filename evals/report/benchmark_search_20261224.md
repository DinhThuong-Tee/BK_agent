# Benchmark search, chấm lại một lượt (20261224)

98 câu, tám câu trả lời mỗi câu; điểm tính trên 89 câu có đáp án. Giám khảo: claude-sonnet-5-6, claude -p, one blind pass, eight answers per question. Retrieval benchmark không đổi, xem `benchmark_search.md`.

| Phương pháp | Đúng đủ | Chấp nhận được (≥1) | Điểm TB | Từ chối nhầm | Từ chối đúng (n=9) | P50 / P95 (s) |
|---|---|---|---|---|---|---|
| BM25 | 0.685 [0.58–0.78] | 0.910 [0.84–0.97] | 0.798 | 0.112 | 1.000 | 4.7 / 7.4 |
| E5 | 0.697 [0.60–0.79] | 0.933 [0.88–0.98] | 0.815 | 0.090 | 1.000 | 4.5 / 5.8 |
| Linear (BM25 + E5 + entity graph) | 0.753 [0.66–0.84] | 0.966 [0.92–1.00] | 0.860 | 0.067 | 1.000 | 6.0 / 13.6 |
| GraphRAG local, chạy trực tiếp | 0.697 [0.61–0.79] | 0.910 [0.84–0.97] | 0.803 | 0.056 | 0.889 | 37.4 / 65.8 |
| GraphRAG global, chạy trực tiếp | 0.483 [0.37–0.58] | 0.876 [0.81–0.94] | 0.680 | 0.112 | 1.000 | 56.6 / 139.8 |
| Hybrid (linear + local, router chọn) | 0.753 [0.65–0.84] | 0.978 [0.94–1.00] | 0.865 | 0.056 | 1.000 | 7.3 / 31.1 |
| Local search của app (có citation) | 0.753 [0.66–0.84] | 0.989 [0.97–1.00] | 0.871 | 0.045 | 1.000 | 29.9 / 45.7 |
| Global search của app (có citation) | 0.708 [0.61–0.80] | 0.944 [0.89–0.99] | 0.826 | 0.079 | 1.000 | 34.7 / 55.1 |

McNemar trên “đúng đủ” (28 cặp, p hiệu chỉnh Holm):

| A | B | chỉ A đúng | chỉ B đúng | p | p Holm |
|---|---|---|---|---|---|
| bm25 | e5 | 12 | 13 | 1.0000 | 1.0000 |
| bm25 | linear | 6 | 12 | 0.2379 | 1.0000 |
| bm25 | local | 14 | 15 | 1.0000 | 1.0000 |
| bm25 | global | 28 | 10 | 0.0051 | 0.1121 |
| bm25 | hybrid | 8 | 14 | 0.2863 | 1.0000 |
| bm25 | local_app | 9 | 15 | 0.3075 | 1.0000 |
| bm25 | global_app | 9 | 11 | 0.8238 | 1.0000 |
| e5 | linear | 7 | 12 | 0.3593 | 1.0000 |
| e5 | local | 13 | 13 | 1.0000 | 1.0000 |
| e5 | global | 29 | 10 | 0.0034 | 0.0777 |
| e5 | hybrid | 6 | 11 | 0.3323 | 1.0000 |
| e5 | local_app | 8 | 13 | 0.3833 | 1.0000 |
| e5 | global_app | 10 | 11 | 1.0000 | 1.0000 |
| linear | local | 16 | 11 | 0.4421 | 1.0000 |
| linear | global | 33 | 9 | 0.0003 | 0.0071 |
| linear | hybrid | 3 | 3 | 1.0000 | 1.0000 |
| linear | local_app | 8 | 8 | 1.0000 | 1.0000 |
| linear | global_app | 5 | 1 | 0.2188 | 1.0000 |
| local | global | 25 | 6 | 0.0009 | 0.0219 |
| local | hybrid | 11 | 16 | 0.4421 | 1.0000 |
| local | local_app | 8 | 13 | 0.3833 | 1.0000 |
| local | global_app | 15 | 16 | 1.0000 | 1.0000 |
| global | hybrid | 7 | 31 | 0.0001 | 0.0031 |
| global | local_app | 5 | 29 | 0.0000 | 0.0011 |
| global | global_app | 10 | 30 | 0.0022 | 0.0533 |
| hybrid | local_app | 6 | 6 | 1.0000 | 1.0000 |
| hybrid | global_app | 6 | 2 | 0.2891 | 1.0000 |
| local_app | global_app | 11 | 7 | 0.4807 | 1.0000 |

## So với điểm chấm tay

| Phương pháp | Đúng đủ, chấm tay | Đúng đủ, judge | Trùng khớp | Kappa | Judge thấp / cao hơn | Lệch 0 với 2 |
|---|---|---|---|---|---|---|
| Linear (BM25 + E5 + entity graph) | 84/89 | 67/89 | 0.764 | 0.150 | 20 / 1 | 1 |
| GraphRAG local, chạy trực tiếp | 85/89 | 62/89 | 0.730 | 0.178 | 24 / 0 | 5 |

## Hai chế độ GraphRAG của app

- Local search của app (có citation): GraphRAG trả kết quả 97/98 câu (còn lại trả lời như linear); 98/98 câu trả lời có citation.
- Global search của app (có citation): GraphRAG trả kết quả 85/98 câu (còn lại trả lời như linear); 98/98 câu trả lời có citation.

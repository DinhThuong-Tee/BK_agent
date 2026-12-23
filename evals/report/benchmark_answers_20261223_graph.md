# App tắt và bật GraphRAG local search (hybrid search đầy đủ)

98 câu real và holdout (89 có đáp án). Mô hình trả lời `deepseek-v4.1-flash`. Bản bật: trả lời mới, giới hạn GraphRAG 45 giây như ứng dụng, index `output/` cũ hơn corpus. Bản tắt: câu trả lời app trong `benchmark_answers_20261220_scope.json`.

Giám khảo: Claude Sonnet 5.6 trong một phiên Claude Code, 196 câu trả lời trộn lẫn, ẩn cấu hình.

Giới hạn khi đọc số:
- Không chạy lại được bằng script, không lưu lý do từng điểm.
- Cấu hình không ẩn hoàn toàn: một số câu trả lời ghi ngày "hôm nay" khác nhau.
- Phiên chấm đã thấy kết quả cũ. Lượt này chấm rộng hơn lượt trước (bản tắt: 0,854 so với 0,798), nên chỉ so hai cột với nhau.
- Chưa chấm tay.

| Metric | Tắt | Bật |
|---|---|---|
| Đúng đủ | 0.854 | 0.854 |
| Chấp nhận được | 0.978 | 0.989 |
| Điểm TB | 0.916 | 0.921 |
| Từ chối nhầm | 0.079 | 0.067 |
| Đúng đủ, 15 câu gọi GraphRAG | 10/15 | 12/15 |

McNemar: chỉ bản bật đúng 2, chỉ bản tắt đúng 2, p = 1,00. GraphRAG được gọi và trả kết quả ở 18/98 câu.

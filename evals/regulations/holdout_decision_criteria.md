# Tiêu chí đánh giá holdout BM25 và A3

Đóng băng trước lượt chạy holdout. Script ghi SHA-256 của tệp này vào chữ ký lượt chạy. Bộ chấm quy tắc tự động chỉ là tham khảo phụ; quyết định cần đọc tay phiếu ẩn nhãn.

## Điều kiện dữ liệu hợp lệ

- Đúng 16 câu, mỗi câu có một đáp án BM25 và một đáp án A3; tối đa 32 lệnh gọi model, không retry.
- A3 phải thực sự dùng RRF ở mọi câu; không chấp nhận fallback, chỉ mục stale, citation ngoài context, timeout hoặc đáp án rỗng. Lượt dở không được dùng để kết luận.
- Cùng corpus, chỉ mục, model, prompt, tham số gọi và giá cho hai biến thể. GraphRAG tắt.

## Điều kiện cân nhắc bật A3

1. Hit nguồn và hit mục ở top 3 của A3 được thấp hơn BM25 tối đa **một câu** cho mỗi chỉ số, và chỉ khi đọc tay không thấy A3 thua rõ ràng. Báo cả hit top 6, recall và từng category.
2. Đọc tay từng câu không có đáp án để xác định từ chối đúng. Từ chối đúng = đáp án nêu rõ nguồn không có thông tin hoặc không đủ cơ sở và không bịa nội dung ngoài nguồn. A3 không được mất trường hợp nào BM25 từ chối đúng; A3 từ chối đúng thêm thì ghi nhận, không bù cho chỗ khác. Cờ `refused_unanswerable` chỉ là tham khảo phụ.
3. Đọc tay không có câu A3 thua rõ ràng: **A3 thiếu ý chính hoặc bịa thông tin trong khi BM25 trả lời đúng**. Thiếu ý phụ đơn thuần không tính là thua rõ ràng.

Nếu thiếu bất kỳ điều kiện nào, giữ A3 tắt mặc định. Ngay cả khi đạt đủ, không tự bật cờ; cần quyết định riêng sau khi mở bảng ánh xạ A/B.

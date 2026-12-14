# Kết quả holdout BM25 và A3

## Phạm vi và dấu vết

- Lượt hợp lệ: attempt 4, 16 câu (12 có nhãn nguồn/mục và 4 không có đáp án), 32 lệnh gọi model, không retry. GraphRAG tắt; A3 thực chạy RRF trên cả 16 câu (`actual_variant=a3`, `score_kind=rrf`), không fallback.
- Báo cáo đã ký: `.cache/embeddings/holdout_bm25_a3_signed_attempt4.json` (SHA-256 `4b5f17850d564266c1ed472bf7ad6dba426150f277f6f57f9c6287c3d036aa26`). Bản sao cùng phiếu mù, bảng ánh xạ và ghi chú ở `../Studen_Rag_backup/holdout_attempt4/`; `sha256.json` tại đó ghi hash từng file. Các tệp `.cache/` không đưa vào Git.
- Tiêu chí đã khóa trước lượt chạy: `holdout_decision_criteria.md`, SHA-256 `ec6cb8750daf6dc94d7273c0fba702a8e18f3cd4295a34161df1b588f25a954a`; report ghi đúng hash này. Ghi chú gốc SHA-256 `51ce3e8deca889a4d1b3bd3978c8773d019337d3427cf6eddf78887ec6fca7cb`; addendum và bản khóa cùng SHA-256 `f3366ebb514caf730518f89a410a151bb0b57f562046c884517eca5042e4290c`.
- Corpus 115 tệp, hash tổng `d2e344e5e02d7ce17d92b75f5e9f5637fece9952208f4175ab68563b4013154b`; manifest SHA-256 `c3e9a309d7ca20cc0e473a3d524105f3b952ac62427431e84a843310465681d8`; chỉ mục `.npz` SHA-256 `6e030f560d1dd1864c351bd61826f82bd626ceb33c6e056c978e5ab015e7ecb5`.

## Truy xuất

Hit = có ít nhất một nhãn nguồn/mục đúng trong top k; recall = trung bình theo câu của tỷ lệ nhãn đúng được tìm thấy. Mẫu số là 12 câu có nhãn, không tính bốn câu không có đáp án. Mỗi ô dưới đây là **BM25 → A3**.

| Category | Số câu | Hit nguồn @3 | Hit mục @3 | Recall nguồn @3 | Recall mục @3 | Hit nguồn @6 | Hit mục @6 | Recall nguồn @6 | Recall mục @6 |
| --- | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: | ---: |
| bhyt | 4 | 4→4 | 4→4 | 70,83→70,83% | 75,00→83,33% | 4→4 | 4→4 | 83,33→83,33% | 83,33→91,67% |
| he_thong_so | 2 | 1→2 | 1→2 | 25,00→58,33% | 25,00→58,33% | 2→2 | 2→2 | 58,33→83,33% | 58,33→83,33% |
| nha_o | 2 | 2→2 | 2→2 | 100→100% | 100→100% | 2→2 | 2→2 | 100→100% | 100→100% |
| thuc_tap | 4 | 4→4 | 4→4 | 87,50→87,50% | 75,00→75,00% | 4→4 | 4→4 | 87,50→100% | 87,50→87,50% |
| **Tổng** | **12** | **11→12** | **11→12** | **73,61→79,17%** | **70,83→79,17%** | **12→12** | **12→12** | **83,33→91,67%** | **83,33→90,28%** |

Nhóm `ngoai_pham_vi` có 4 câu không có nhãn nguồn/mục, nên hit và recall không áp dụng.

## Đọc tay sau khi ghép ánh xạ

Trong 12 câu có đáp án: A3 hơn 2 (h002, h003), BM25 hơn 6 (h001, h004–h007, h011), hòa 4 (h008–h010, h012). Cả hai từ chối đúng 4/4 câu không có đáp án theo ghi chú đã khóa. Cờ từ chối và bộ chấm tự động chỉ là tham khảo phụ.

Lưu ý khi đọc h007/h011: ghi chú mù ghi **A hơn** ở hai câu này, nhưng ánh xạ của riêng từng câu cho biết **A = BM25**. Diễn giải hai câu này thành A3 hơn là mâu thuẫn với bảng ánh xạ. Sáu câu BM25 hơn gồm các trường hợp trình bày tốt hơn; h003 là trường hợp ghi chú đánh giá A thiếu ý chính, và A ở h003 là BM25.

## Đối chiếu ba tiêu chí đã khóa

| Tiêu chí | Kết quả |
| --- | --- |
| 1. Hit nguồn/mục top 3 của A3 không thấp hơn BM25 quá một câu, và không có câu A3 thua rõ khi đọc tay | Đạt: cả hai hit tăng 1 câu (11→12). Không có ghi chú A3 thiếu ý chính hoặc bịa khi BM25 đúng. Hit top 6 và recall được báo ở bảng trên. |
| 2. A3 không mất trường hợp từ chối đúng nào của BM25 | Đạt: đọc tay 4/4 ở cả hai biến thể. |
| 3. Không có câu A3 thua rõ (thiếu ý chính hoặc bịa khi BM25 đúng) | Đạt theo ghi chú hiện có: sáu câu BM25 hơn vì trình bày; không ghi nhận A3 thua rõ theo định nghĩa đã khóa. |

Đạt ba tiêu chí **không tự động bật A3**: tài liệu tiêu chí yêu cầu quyết định riêng. Quyết định hiện tại là **giữ A3 tắt mặc định**, BM25 tiếp tục là đường mặc định.

## Lịch sử lượt chạy và chi phí

| Attempt | Trạng thái | Lý do dừng / cấu hình | Lệnh đã gọi | Chi phí có usage (USD) |
| --- | --- | --- | ---: | ---: |
| 1 | Invalid | h001/BM25 timeout ở 45 giây; báo cáo ghi `bm25_usage_missing` vì timeout không có usage | 1 | 0 (phí phía proxy của lệnh timeout chưa xác định) |
| 2 | Invalid | h005/A3 timeout ở 45 giây, lệnh thứ 10; báo cáo ghi `a3_usage_missing` | 10 | 0,019669 (chưa gồm lệnh timeout) |
| 3 | Invalid | h001/A3 rỗng, `finish_reason=length`, 1.600 reasoning token; timeout 180 giây | 2 | 0,005633 |
| 4 | Complete | Timeout 180 giây; `max_tokens=4000` cho cả hai đường, SDK retry 0, không fallback | 32 | 0,071407 |

Attempt 4 ghi 79.417 token đầu vào, 27.624 token đầu ra; phí tính từ usage và giá 0,44/1,32 USD mỗi triệu token vào/ra, dưới trần 0,25 USD. Tổng phí thực của các lệnh timeout ở attempt 1–2 không được proxy báo, nên không thể cộng thành tổng chi phí chính xác cho bốn attempt.

## Giới hạn

Chỉ có 16 câu và một người đọc tay. Đánh giá tốt hơn ở vài câu là nhận xét về chất lượng trình bày, không đồng nghĩa A3 đạt chất lượng ổn định trên dữ liệu khác. Phiếu mù hoán vị A/B theo từng câu; h007/h011 dễ gây mâu thuẫn diễn giải nếu coi A là cùng một biến thể cho toàn bộ phiếu. Chưa có đánh giá độc lập lần hai; không dùng bộ chấm tự động để thay thế đọc tay.

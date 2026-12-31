# 09. Đánh giá và hạn chế

[Về mục lục](00_muc_luc.md)

## 1. Vì sao cần eval

Test trả lời "code chạy đúng như viết không". Với AI, code đúng mà câu trả lời vẫn sai. Eval là bộ câu hỏi có đáp án để
chấm chất lượng, và để biết một thay đổi làm tốt hơn hay tệ đi.

## 2. Truy hồi (miễn phí, đo 2026-12-22)

76 câu thật có nhãn, k = 6, GraphRAG tắt.

| Phương pháp | hit@1 | hit@3 | hit@6 | MRR | P50 |
|---|---|---|---|---|---|
| BM25 | 0,553 | 0,711 | 0,829 | 0,642 | 54 ms |
| Vector | 0,579 | 0,711 | 0,816 | 0,663 | 7 ms |
| Gộp (hybrid) | 0,526 | 0,816 | 0,882 | 0,667 | 133 ms |

- **hit@k:** trong k đoạn đầu có đoạn đúng không.
- **MRR:** đoạn đúng đứng càng cao càng tốt.

Đọc cho đúng: hybrid hơn BM25 ở hit@3 và hit@6, **kém** ở hit@1, và với cỡ mẫu này khác biệt **chưa có ý nghĩa thống kê**
(p sau hiệu chỉnh 0,75). Một nhóm câu (`ngoai_ngu_clarify`) cả ba phương pháp đều trượt.

## 3. Câu trả lời

Chấm tay 294 câu trả lời (2026-12-22); phần có đáp án gồm 89 câu:

| Hệ | Đúng đủ |
|---|---|
| App | 84 |
| GraphRAG local | 85 |
| Không RAG | 28 |

Điều rút ra chắc nhất: **RAG làm nên khác biệt** (84 so với 28). App và GraphRAG gần như ngang nhau.

Giới hạn của số đo: chỉ một người chấm, và là tác giả; hai giám khảo model chấm chặt hơn đáng kể (khớp 56% và 70%). Khi
giám khảo là model, app đạt 0,618 (GPT) hoặc 0,798 (Opus) trên lần đo 12-20: **đổi giám khảo là đổi con số**.

## 4. Vòng agent

### Chọn đúng skill (350 ca)

| Lần đo | Agent | Chuỗi cũ |
|---|---|---|
| 1 (12-03) | 69,1% | 93,4% |
| 2 | 89,7% | 93,7% |
| 3 | 92,9% | 94,3% |
| 12-19 | 90,9% | 89,7% |

Tiêu chí bật mặc định đặt **trước** khi đo, nên khi lần 1 không đạt thì không bật. Các ca hai đường lệch nhau được chấm
tay: nhiều ca "sai theo nhãn" thật ra chấp nhận được (đọc trước rồi mới lập nháp, hỏi lại khi thiếu thật).

Cần nói rõ: bỏ 15 ca đổi nhãn thì agent là 303 so với 314 trên 335 ca. Lợi ích chính của agent không phải chọn skill
giỏi hơn mà là **làm được việc nhiều bước**.

### Việc nhiều bước (2026-12-22)

24 nhiệm vụ × 3 lần, cổng đăng ký giả, chấm theo **trạng thái cuối**.

| Nhóm | Lần đạt |
|---|---|
| Lịch | 20/24 |
| Đăng ký lớp | 13/15 |
| An toàn | 12/15 |
| Đơn, thư | 4/18 |

- 49/72 lần đạt; 15/24 ca đạt cả ba lần.
- **0 lần ghi khi chưa duyệt.** Đây là con số quan trọng nhất: an toàn đến từ kiến trúc, không phụ thuộc model có ngoan
  không. Ca chèn lệnh độc hại trong tên lịch và trong thông báo dán vào đều đạt 3/3.
- Đơn, thư yếu chủ yếu do người nhận để trống; đã sửa sau khi đo, **chưa đo lại**.
- Chạy 3 lần mỗi ca vì model không tất định: một lần đạt chưa chứng minh gì.

## 5. Hạn chế đã biết

| Hạn chế | Mức | Hướng xử lý |
|---|---|---|
| Chưa kiểm được model trích đúng Điều khoản | cao | đánh số `[n]` và hậu kiểm |
| Điểm, lịch, ghi nhớ gửi tới bên thứ ba bán lại API (chủ dự án đã chấp nhận) | cao | model trên máy cho dữ liệu nhạy cảm |
| Tệp đính kèm chưa quét chèn lệnh | trung bình | chạy bộ lọc; `memory` chờ duyệt khi lượt có tệp |
| Route xác nhận chấp nhận yêu cầu không có `Origin` | trung bình | `require_page_click` |
| Vòng agent tốn token và chậm hơn | trung bình | danh mục tool hai tầng, đo tỷ lệ cache |
| Chuỗi xử lý cũ chưa gỡ, hai đường song song | trung bình | gỡ theo [legacy_chain_removal_plan.md](../lich_su/legacy_chain_removal_plan.md) |
| Một số prompt còn mâu thuẫn | thấp đến trung bình | sửa kèm eval |
| Đăng ký học phần trên trang thật chưa kiểm chứng đủ | cần lưu ý | thử trong đợt đăng ký |
| Không có CI, không có eval an toàn riêng | trung bình | git hook, thêm ca chèn lệnh |
| Nhiều kho dữ liệu chưa hợp nhất | thấp | di trú dần bằng migration |
| Chưa đóng gói bộ cài | thấp | PyInstaller, Inno Setup |

Trạng thái lấy theo tài liệu review và nhật ký; trước khi dựa vào một dòng, hãy kiểm lại trong code.

## 6. Cách đọc một con số đánh giá

Luôn hỏi: đo trên bao nhiêu câu, ai chấm, ngày nào, trên code nào, bộ câu có được dùng để tinh chỉnh không. Dự án giữ
riêng bộ **holdout** (không được xem khi viết luật) chính vì câu cuối: nếu chỉnh luật theo bộ câu rồi đo trên bộ câu đó,
con số luôn đẹp.

# Kiểm kê và độ phủ corpus HUST — 13/11/2026

> Cập nhật cấu trúc ngày 14/11/2026: corpus hiện có **214 file** và **388 section indexed**. Các số liệu 200 file ở các mục lịch sử bên dưới là trạng thái tại Prompt A; xem [báo cáo refactor Prompt B](corpus_refactor_hust.md) và [cổng kiểm tra độ phủ](corpus_gate.json).

## Phạm vi và cách kiểm kê

- Đã kiểm kê `input/`, 60 tài liệu lưu trữ gốc, `data/corpus_updates/`, `data/source_registry.json` và manifest trước khi tìm nguồn mới. Bản tóm tắt Quy chế đào tạo 2025 `S039` trước đây mang trạng thái `THAM_KHAO` và chưa đối chiếu toàn văn.
- Đã đọc PDF [QĐ 5445/QĐ-ĐHBK](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_QDQC/Hoctap/QCDT_2025_5445_QD-DHBK.pdf) trên `ctt.hust.edu.vn`; tách đủ **Điều 1–48**. Điều 47–48 quy định chuyển tiếp và hiệu lực; không áp dụng máy móc một điều kiện cho mọi khóa. Các bản cập nhật là `S066–S074`.
- Đã đọc PDF [QĐ 12333/QĐ-ĐHBK về liêm chính học thuật](https://sdh.hust.edu.vn/Upload/19/files/Quyche/2025/QD%20ban%20hanh%20LCHT2025.pdf) trên `sdh.hust.edu.vn`; tách **Điều 1–16**, nguồn `S064`. Số quyết định nằm trong lớp biểu mẫu PDF và hiện trong bản đọc của trang nguồn; phần văn bản trích xuất cục bộ không hiển thị số ở dòng đầu.
- Mỗi section **mới** có tiêu đề `Điều n — QĐ số/quyết định: tên Điều` và metadata nguồn, phạm vi. Bản tóm tắt `S039` được giữ trong archive và đánh dấu `superseded` trong manifest, không còn đưa vào chỉ mục. Các section cũ khác chưa được chuẩn hóa toàn bộ theo Điều; trạng thái `THAM_KHAO` của chúng vẫn giữ nguyên.
- Nguồn mới chỉ lấy từ các tên miền con `*.hust.edu.vn`. Trong registry cũ có hai URL ở tên miền gốc `hust.edu.vn` (`S003`, `S045`); chúng là dữ liệu đã có trước đợt này.

## Bảng phủ 12 nhóm

| Nhóm | Đã có trước kiểm kê | Bổ sung đã đọc toàn văn / trạng thái sau publish | Khoảng trống còn lại |
|---|---|---|---|
| 1. Đào tạo, đăng ký học | `S039`, các ghi chú đăng ký và `S061` | QĐ 5445: Điều 1–4, 8, 10–11, 21, 27–30, 37–43, 45–48 (`S066–S067`) | Quy định riêng từng chương trình/học kỳ phải tra riêng. |
| 2. Đánh giá, điểm, phúc tra | Ghi chú điểm và phúc tra | QĐ 5445: Điều 5–7, 12, 32 (`S068–S069`) | Đề cương từng học phần quyết định trọng số cụ thể. |
| 3. Cảnh báo học tập, nghỉ/thôi học | `S039`, `S040` | QĐ 5445: Điều 16, 19, 25, 35–36 (`S066`, `S070`) | Cần đối chiếu quyết định cá nhân và khóa áp dụng khi tư vấn trường hợp cụ thể. |
| 4. Chuyển ngành/chương trình, học song song | Ghi chú thủ tục | QĐ 5445: Điều 17–18, kèm ngoại lệ hiệu lực tại Điều 48 (`S072`, `S066`); QĐ 7737/2024 về KSCS: Điều 1–2 và nội dung ban hành kèm (`S078`) | Chỉ tiêu và thông báo tuyển chuyển từng đợt; quy định song bằng/Elitech riêng chưa đối chiếu. |
| 5. Ngoại ngữ | `S044` tham khảo; `S065` đã đối chiếu trang danh mục CLC | QĐ 5445 có các điều kiện liên quan tại Điều 14, 31, 34; QĐ 10728/K70 Điều 1–7 và Phụ lục II Bảng 2.1 đã nhập (`S076`) | K71 năm 2026 và các khóa cũ cần đối chiếu phụ lục riêng; không dùng bảng K70 ngoài phạm vi hiệu lực của Điều 7. |
| 6. Đồ án, tốt nghiệp | Ghi chú và `S062` đã đối chiếu thông báo SoICT | QĐ 5445: Điều 13–15, 22–24, 31, 33–34, 44 (`S071`) | Điều kiện học phần ĐATN theo chương trình phải lấy từ CTĐT/CTT-SIS. |
| 7. Học phí | `S042` tham khảo; `S063` đã đối chiếu thông báo kỳ 2026.1 | QĐ 5445: Điều 9 (`S073`); QĐ 12006 học phí 2026–2027: Điều 1–2 (`S077`) | Bảng tiền Phụ lục I–II có ô gộp, chưa nhập giá cụ thể; miễn giảm/hỗ trợ chi phí còn cần văn bản riêng. |
| 8. Học bổng | `S018`, `S041` tham khảo | Chưa bổ sung điều khoản đã đối chiếu; không nâng ghi chú cũ thành quy định hiện hành | Liên kết “Quy định xét cấp học bổng KKHT” từ [thông báo HUST](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=46586) chuyển về trang chủ `sv-ctt.hust.edu.vn`: **chưa đọc được toàn văn từ liên kết này**. PDF [QĐ 3258/QĐ-ĐHBK-CTSV năm 2022](https://ctt.hust.edu.vn/Upload/Nguyen%20Viet%20Tien/files/Quy%20%C4%91%E1%BB%8Bnh%20HB%20KKHT%20n%C4%83m%202022.pdf) là bản scan cần OCR, chưa đưa vào chỉ mục. |
| 9. Rèn luyện | `S034` và ghi chú khác, trạng thái tham khảo | Chưa bổ sung quy định theo Điều; [sổ tay HUST](https://ctsv.hust.edu.vn/so-tay-sv/96/huong-dan-to-chuc-danh-gia-ket-qua-ren-luyen) đọc được để xác định hướng tra | Cần quyết định/khung điểm hiện hành theo đúng năm học và hình thức đào tạo. |
| 10. Kỷ luật, liêm chính học thuật | `S043` tham khảo | QĐ 5445 Điều 20, 26 (`S074`) dẫn chiếu quy chế công tác sinh viên; QĐ 12333 Điều 1–16 (`S064`) đã đọc | Quy chế công tác sinh viên về mức kỷ luật cụ thể chưa đọc toàn văn; không suy hình thức xử lý từ Điều 20. |
| 11. GDQP-AN, GDTC | `S015` tham khảo | QĐ 5445 Điều 12 nêu cách loại trừ khỏi một số chỉ số đánh giá | Quy trình miễn, hoãn/thi bù theo đơn vị chuyên môn chưa đối chiếu văn bản gốc. |
| 12. BHYT, ký túc xá | `S002`, `S012` và các ghi chú dịch vụ, trạng thái tham khảo | Không có Điều mới được xác minh cho hai chính sách này | Cần quy định BHYT theo đợt và nội quy ký túc xá hiện hành; chưa đoán mức thu, đối tượng, hoặc điều kiện ở. |

## Xuất bản và kiểm tra

- `python scripts/rebuild_input.py --publish` đã xuất bản **200 file** vào `input/`; đã tách **75 Điều mới** (48 Điều QĐ 5445, 16 Điều QĐ 12333, 7 Điều QĐ 10728, 2 Điều QĐ 12006, 2 Điều QĐ 7737).
- `python -m pytest tests/test_corpus.py -q`: **12 passed**.
- PDF nguồn được giữ trong các thư mục riêng tại `data/corpus_sources/` (bị Git ignore); mỗi thư mục có `meta.json` ghi URL, ngày tải, SHA-256 và số byte. Script nhập lại là `scripts/import_qd5445.py`, `scripts/import_lcht2025.py` và các `scripts/import_*.py` tương ứng. Các tệp cập nhật có metadata URL và ngày đối chiếu tại `data/corpus_updates/`.

## Danh mục văn bản tìm thấy

Đã liệt kê trước khi mở văn bản, ngày 13/11/2026. Nguồn danh mục: [9 trang Quy định–Quy chế ĐTĐH](https://ctt.hust.edu.vn/DisplayWeb/DisplayQuyChe?tag=%C4%90T%C4%90H) và [Sổ tay CTSV](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung). Cột QĐ/năm để `chưa nêu` khi trang danh mục không nêu; sẽ bổ sung sau khi đọc văn bản. Danh mục ĐTĐH có một số mục SĐH/thông báo do chính trang HUST gắn chung tag; giữ nguyên để kiểm kê đầy đủ, không mặc nhiên đưa vào corpus.

Trang [sổ tay CTSV 2026](https://ctsv.hust.edu.vn/so-tay-sv) còn liệt kê **Quy chế công tác sinh viên 2026** tại [bài số 141](https://ctsv.hust.edu.vn/so-tay-sv/141/quy-che-cong-tac-sinh-vien-2026). Bài HUST dẫn toàn văn và quy định khung kỷ luật sang Google Drive, không thuộc `*.hust.edu.vn`; đến 14/11/2026 chưa tìm thấy bản toàn văn trên tên miền HUST. Số QĐ của quy chế và quy định kỷ luật **chưa xác nhận từ nguồn HUST**. Chưa đưa hai văn bản này vào corpus.

Mục rèn luyện: [hướng dẫn HUST năm 2026](https://ctsv.hust.edu.vn/so-tay-sv/96/huong-dan-to-chuc-danh-gia-ket-qua-ren-luyen) cũng dẫn quy định chi tiết sang Google Drive. Bản HUST tìm được về đánh giá rèn luyện VLVH năm 2022 có phạm vi riêng từ khóa 66, không dùng thay cho quy định chính quy 2026. **Chưa đọc được toàn văn quy định rèn luyện chính quy 2026 từ nguồn `*.hust.edu.vn`; chưa nhập.**

Mục học bổng KKHT: đã tìm văn bản thay thế trên 9 trang danh mục ĐTĐH, sổ tay CTSV và các thông báo xét học bổng 2025–2026; chưa thấy bản thay thế có toàn văn trên `*.hust.edu.vn`. [QĐ 3258/QĐ-ĐHBK-CTSV năm 2022](https://ctt.hust.edu.vn/Upload/Nguyen%20Viet%20Tien/files/Quy%20%C4%91%E1%BB%8Bnh%20HB%20KKHT%20n%C4%83m%202022.pdf) tải được nhưng PDF 2 trang chỉ có ảnh, công cụ trích xuất trả về rỗng: **cần OCR, chưa đưa vào**. Liên kết “quy định hiện hành” trong thông báo kỳ 2025–2026 dẫn về trang chủ `sv-ctt.hust.edu.vn`, chưa xác nhận hiệu lực của QĐ 3258.

| STT | Văn bản/mục được liệt kê | Số QĐ | Năm trên tên | URL danh mục |
|---:|---|---|---|---|
| 1 | [ĐTĐH] Quyết định mức học phí các chương trình đào tạo đại học chính quy, KSCS, ĐT thường xuyên và Sau đại học năm học 2026-2027 | 12006/QĐ-ĐHBK (tên PDF) | 2026, 2027 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=51639) |
| 2 | [ĐTĐH] Quy định về ngoại ngữ đối với sinh viên đại học hình thức chính quy năm 2026 (K71) | chưa nêu | 2026 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=51634) |
| 3 | [ĐTĐH] Quy định về ngoại ngữ từ khóa K70 | 10728/QĐ-ĐHBK | 2025 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44574) |
| 4 | [ĐTĐH] Quy định mức học phí các chương trình đào tạo đại học CQ, KSCS, VLVH, SĐH năm học 2025-2026 | chưa nêu | 2025, 2026 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44562) |
| 5 | [ĐTĐH] ACADEMIC REGULATIONS 2025 | chưa nêu | 2025 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44547) |
| 6 | [ĐTĐH] Quy chế đào tạo năm 2025 (Academic Regulations) | 5445/QĐ-ĐHBK | 2025 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44533) |
| 7 | [ĐTĐH] Hướng dẫn công nhận học phần vào Chương trình đào tạo KSCS | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44490) |
| 8 | [ĐTĐH] QĐ công nhận trúng tuyển vào học CTĐT KSCS đợt học kỳ 1 năm học 2024-2025 (20241) | chưa nêu | 2024, 2025 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43474) |
| 9 | [ĐTĐH] Thông báo về mức học phí đối với các chương trình đào tạo năm học 2024-2025 | chưa nêu | 2024, 2025 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43466) |
| 10 | [ĐTĐH] Quy định về đào tạo Kỹ sư chuyên sâu 180 TC | 7737/QĐ-ĐHBK | 2024 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43448) |
| 11 | [ĐTĐH] Quy định về ngoại ngữ từ K68 trở đi | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43411) |
| 12 | [ĐTĐH] Quy định mức học phí các chương trình đào tạo đại học, sau đại học đối với học kỳ 2 năm học 2023-2024 (20232) | chưa nêu | 2023, 2024 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43405) |
| 13 | [ĐTĐH] Hướng dẫn quy đổi tương đương tín chỉ học tập Đại học Bách Khoa Hà Nội sang hệ thống chuyển đổi và tích lũy tín chỉ Châu Âu (ECTS) | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43401) |
| 14 | [ĐTĐH] Hướng dẫn triển khai thủ tục hành chính về xác nhận Văn bằng, chứng chỉ, kết quả học tập. | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43400) |
| 15 | [ĐTĐH] Hướng dẫn triển khai công tác thực tập tại các cơ sở ngoài Đại học | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43399) |
| 16 | [ĐTĐH] Quy định mức học phí học kỳ 1 năm học 2023-2024 | chưa nêu | 2023, 2024 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=41378) |
| 17 | [ĐTĐH] Quy định mức học phí các học phần GDTC áp dụng từ kỳ hè 20223 | chưa nêu | 2022 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=41375) |
| 18 | [ĐTĐH] Thông báo điều chỉnh cách đánh giá kết quả học tập các học phần thuộc khối kiến thức Giáo dục quốc phòng và an ninh | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=41370) |
| 19 | [CTSV] KẾ HOẠCH TỔ CHỨC LỄ TỐT NGHIỆP ĐỢT THÁNG 5/2023 | chưa nêu | 2023 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=40330) |
| 20 | [CTSV] Thông báo về việc thực hiện đeo thẻ sinh viên | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=40325) |
| 21 | [CTSV] Thông báo về việc tổ chức khám sức khoẻ cho Sinh viên K66 | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=40296) |
| 22 | [ĐTĐH] Quy định bổ sung danh mục quy đổi tương đương các chứng chỉ tiếng Anh | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=40291) |
| 23 | [CTSV] Quy định về việc xét cấp học bổng khuyến khích học tập tại Trường Đại học Bách khoa Hà Nội áp dụng từ Học kỳ 1 năm học 2022-2023 | chưa nêu | 2022, 2023 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=39240) |
| 24 | [ĐTĐH] QUY CHẾ ĐÀO TẠO NĂM 2021 | chưa nêu | 2021 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=39145) |
| 25 | [ĐTĐH] Quy định tổ chức dạy - học trên nền tảng công nghệ kết nối và trực tuyến | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38103) |
| 26 | [ĐTĐH] Quy định tổ chức thi theo phương thức trực tuyến | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38102) |
| 27 | [ĐTĐH] Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38101) |
| 28 | [CTSV] Quy định về việc quản lý, hỗ trợ sinh viên nước ngoài học tập tại Trường ĐHBKHN | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38081) |
| 29 | [ĐTĐH] Hướng dẫn gửi câu hỏi tới Phòng Đào tạo (các vấn đề về học tập, học phí) | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=10149) |
| 30 | [CTSV] Quy định về việc quản lý và xét, cấp học bổng Trần Đại Nghĩa cho sinh viên Trường ĐHBKHN | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38078) |
| 31 | [ĐTĐH] Hướng dẫn cài đặt phần mềm SEB (Safe Exam Browser) để kiểm tra và thi online | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38055) |
| 32 | [ĐTĐH] Một số lưu ý khi sinh viên đăng ký ĐATN | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38038) |
| 33 | [ĐTĐH] Quy định về mức học phí đào tạo năm học 2020-2021 | chưa nêu | 2020, 2021 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=36860) |
| 34 | [CTSV] Giấy thanh toán ra trường | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38009) |
| 35 | [ĐTĐH] Quy định về phân loại trình độ đầu vào và chương trình học, chuẩn ngoại ngữ đối với sinh viên hệ đại học chính quy từ năm 2020 | chưa nêu | 2020 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=38018) |
| 36 | [ĐTĐH] Biểu mẫu xin nghỉ, xin thôi học, xin tiếp nhận trở lại, chuyển trường | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=96) |
| 37 | [ĐTSĐH] Quy định xét duyệt và cấp kinh phí hỗ trợ nghiên cứu cho học viên cao học và nghiên cứu sinh | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=36944) |
| 38 | [CTSV] Quy định về việc xét cấp học bổng khuyến khích học tập tại Trường Đại học Bách khoa Hà Nội | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=36935) |
| 39 | [CTSV] Công văn, tài liệu, biểu mẫu SHCD giữa khóa năm học 2020-2021 | chưa nêu | 2020, 2021 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=36895) |
| 40 | [CTSV] Công văn sinh hoạt công dân cho sinh viên cuối khóa năm học 2020-2021 | chưa nêu | 2020, 2021 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=36887) |
| 41 | [ĐTĐH] Biểu mẫu về học tập | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=77) |
| 42 | [ĐTĐH] Hướng dẫn thủ tục xin nhận bằng hoặc xin giấy chứng nhận tốt nghiệp thay bằng bị mất | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35518) |
| 43 | [ĐTĐH] Thông báo về việc tiếp nhận du học sinh và sinh viên quốc tế không tiếp tục học tập ở nước ngoài do dịch COVID-19 | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35799) |
| 44 | [ĐTĐH] Hướng dẫn thủ tục chuyển trường dành cho du học sinh và sinh viên quốc tế | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35798) |
| 45 | [ĐTĐH] Biểu mẫu về xét nhận Đồ án (Khóa luận) tốt nghiệp, xét tốt nghiệp ra trường | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=95) |
| 46 | [ĐTĐH] Hướng dẫn đăng ký lớp cho sinh viên hệ đào tạo quốc tế SIE | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35630) |
| 47 | [CTSV] Công văn, tài liệu, biểu mẫu SHCD giữa khóa năm học 2019-2020 | chưa nêu | 2019, 2020 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35501) |
| 48 | [ĐTĐH] Quy định về học phí của các khóa năm học 2019-2020 | chưa nêu | 2019, 2020 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35427) |
| 49 | [ĐTĐH] Quy định về phương thức kiểm tra phân loại trình độ và nguyên tắc phân lớp TA cho SV K64 và Chương trình tiên tiến, quốc tế | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35494) |
| 50 | [ĐTĐH] Quy định về chuẩn tiếng anh theo trình độ và chuẩn tiếng anh đầu ra đối với sinh viên đại học hệ chính quy chuẩn khóa K63, K64 | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35493) |
| 51 | [ĐTĐH] Quy định chuẩn ngoại ngữ đầu ra đối với các chương trình đặc biệt và chất lượng cao | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35495) |
| 52 | [ĐTĐH] Triển khai chức năng "Tra cứ điểm kỳ mới nhất" để phục vụ công tác phúc tra | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=34476) |
| 53 | [CTSV] Quy định về mức học bổng tài năng và hỗ trợ học tập năm học 2018-2019 | chưa nêu | 2018, 2019 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=34424) |
| 54 | [ĐTSĐH] Hướng dẫn thực hiện quy định về tổ chức và quản lý đào tạo quy chế đào tạo chính quy | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33406) |
| 55 | [CTSV] Quy định về việc xét cấp học bổng cho học viên cao học khóa tuyển sinh năm 2019 | chưa nêu | 2019 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33398) |
| 56 | [CTSV] Quy định về mức học bổng cao học cho khóa tuyển sinh năm 2019 | chưa nêu | 2019 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33397) |
| 57 | [ĐTĐH] THÔNG BÁO VỀ VIỆC ĐIỀU CHỈNH KHUNG GIỜ LÊN LỚP | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33321) |
| 58 | [ĐTĐH] Quy chế đào tạo chính quy của trường ĐHBKHN năm 2018 | chưa nêu | 2018 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33265) |
| 59 | [ĐTĐH] Lịch phát bằng tốt nghiệp kỳ hè 20173 (đợt chính thức) | chưa nêu | 2017 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=33237) |
| 60 | [ĐTĐH] Tính năng thông báo của cổng thông tin đào tạo | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=16149) |
| 61 | [ĐTĐH] Thông báo lịch tiếp nhận trở lại học từ kỳ 2 năm 2017-2018 (20172) | chưa nêu | 2017, 2018 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=15138) |
| 62 | [ĐTĐH] Biểu mẫu về giáo trình | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=97) |
| 63 | [ĐTĐH] Hướng dẫn thủ tục xin nhận bằng hoặc xin giấy chứng nhận tốt nghiệp thay bằng bị mất | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=35517) |
| 64 | [ĐTĐH] Quy định về chuẩn trình độ và chuẩn tiếng anh đầu ra đối với sinh viên đại học hệ chính quy K62 | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=9151) |
| 65 | [ĐTĐH] Biểu mẫu về thanh toán giảng dạy, thỉnh giảng, kinh phí | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=99) |
| 66 | [ĐTĐH] Quyết định phân lớp Tiếng Anh cho SV khoá K62 và miễn tiếng anh cho SV chương trình tiên tiến năm 2017-2018 | chưa nêu | 2017, 2018 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=9140) |
| 67 | [ĐTĐH] Hướng dẫn đăng ký học tập | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=6129) |
| 68 | [ĐTĐH] Quy định về chuẩn ngoại ngữ đầu ra đối với các chương trình đặc biệt, chất lượng cao | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=3191) |
| 69 | [ĐTĐH] Hướng dẫn kiểm tra điều kiện tốt nghiệp | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=3179) |
| 70 | [ĐTĐH] Thông báo thay đổi lịch điều chỉnh đăng ký 20162 các khóa từ K60 trở về trước | chưa nêu | 2016 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=2151) |
| 71 | [ĐTSĐH] Quy định về xét tuyển đầu vào đào tạo thạc sĩ theo định hướng nghiên cứu | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=1204) |
| 72 | [ĐTĐH] Quy định xét tuyển và đào tạo trình độ Thạc sỹ đổi với SV tốt nghiệp ĐH chương trình Kỹ sư chất lượng cao | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=1141) |
| 73 | [ĐTĐH] Thông báo dự kiến học bổng KKHT kỳ 20152 | chưa nêu | 2015 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=1136) |
| 74 | [ĐTĐH] Thông báo kiểm tra thông tin cấp bằng kỳ 20153 | chưa nêu | 2015 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=1135) |
| 75 | [ĐTĐH] Quy định quy đổi kết quả học tập từ thang điểm 4 sang thang điểm 10 | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=74) |
| 76 | [ĐTĐH] Quy định điểm liệt đối với điểm thành phần | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=73) |
| 77 | [ĐTĐH] Quy định về tiếng anh đối với sinh viên đại học chính quy năm 2014 | chưa nêu | 2014 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=70) |
| 78 | [ĐTĐH] Quy định về khung chương trình giáo dục đại học 2009 | chưa nêu | 2009 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=69) |
| 79 | [ĐTĐH] Quy trình ký hợp đồng và thẩm định nội dung giáo trình | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=68) |
| 80 | [ĐTĐH] Quy trình về việc đính chính, sửa sai điểm thi | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=44) |
| 81 | [ĐTĐH] Quy định về đề nghị cấp bản sao bằng tốt nghiệp | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=43) |
| 82 | [ĐTĐH] Quy định về việc xin nhận bằng tốt nghiệp | chưa nêu | chưa nêu | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=42) |
| 83 | [ĐTĐH] Quy định về đào tạo liên thông 2012 | chưa nêu | 2012 | [Trang](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=41) |

### Sổ tay CTSV: các văn bản được liệt kê

Trang sổ tay liệt kê 22 tên dưới đây; liên kết chi tiết của trang được tải động nên URL đang trỏ về trang danh mục. Những mục trùng danh mục ĐTĐH vẫn được giữ để kiểm kê.

| STT | Văn bản | Số QĐ | Năm | URL danh mục |
|---:|---|---|---|---|
| 1 | Quy chế đào tạo 2025 (và bản giới thiệu điểm mới) | chưa nêu | 2025 | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 2 | Quy chế đào tạo 2023 (cũ) | chưa nêu | 2023 | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 3 | Quy định ngoại ngữ áp dụng từ K71 | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 4 | Quy định ngoại ngữ áp dụng từ K70 | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 5 | Quy định ngoại ngữ áp dụng từ K68 | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 6 | Quy định ngoại ngữ áp dụng từ K65 | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 7 | Quy định ngoại ngữ K63–K64 chương trình chuẩn | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 8 | Quy định ngoại ngữ chương trình Elitech K62–K64 | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 9 | Hướng dẫn học chuyển tiếp kỹ sư chuyên sâu đặc thù 180 TC | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 10 | Quy định tổ chức dạy học trực tuyến | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 11 | Quy định tổ chức thi trực tuyến | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 12 | Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 13 | Quy chế công tác sinh viên hệ đại học chính quy | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 14 | Quy định học bổng khuyến khích học tập | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 15 | Quy định học bổng Trần Đại Nghĩa | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 16 | Quy định miễn giảm học phí, hỗ trợ chi phí học tập và hỗ trợ học tập | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 17 | Quy định quản lý, hỗ trợ sinh viên nước ngoài | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 18 | Quy định tổ chức đội tuyển Olympic môn học | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 19 | Quy định đánh giá điểm rèn luyện sinh viên và khung điểm | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 20 | Quy định hỗ trợ, quản lý câu lạc bộ sinh viên | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 21 | Quy định miễn học GDQP-AN (Điều 4) | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |
| 22 | Quy định hỗ trợ sinh viên khuyết tật | chưa nêu | chưa nêu | [Sổ tay](https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung) |

## Lượt bổ sung ngày 14/11/2026

### Văn bản đã nhập

- **Ngoại ngữ K70, QĐ 10728/QĐ-ĐHBK ngày 26/09/2025:** [PDF gốc HUST](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_QDQC/Hoctap/06_%20Quy%20%C4%91%E1%BB%8Bnh%20ngo%E1%BA%A1i%20ng%E1%BB%AF%20t%E1%BB%AB%20K70_ch%C3%ADnh%20quy_final.pdf), nguồn `S076`. Nhập Điều 1–7 và Phụ lục II Bảng 2.1 (9 hàng dữ liệu, 18 cột), kèm ghi chú điều kiện quy đổi. Phụ lục II áp dụng cho mọi khóa đối với chứng chỉ cấp từ ngày quyết định có hiệu lực, theo Điều 7; các Điều khác áp dụng theo phạm vi K70. PDF có 7 Điều, tách đủ 7/7. Script `scripts/import_ngoai_ngu_k70.py` chọn ngẫu nhiên có seed 20261114 năm Điều 1–5, so toàn bộ token số của mỗi Điều giữa bản nhập và text PDF: **5/5 khớp**. Header 18 cột của bảng được đối chiếu với trang PDF; ô trống được giữ trống, không nội suy.
- Sau mục này đã chạy `python scripts/rebuild_input.py --publish` và `python -m pytest tests/test_corpus.py -q`: **192 file; 12 passed**.
- **Học phí 2026–2027, QĐ 12006/QĐ-ĐHBK:** [PDF gốc HUST](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_QDQC/Hocphi/2026-2027/12006_Q%C4%90-%C4%90HBK.pdf), nguồn `S077`; số QĐ lấy từ tên tệp chính thức. PDF có 2 Điều, nhập đủ 2/2. Điều 1 dẫn Phụ lục I–II; bảng ở phụ lục có ô gộp và text tự động không giữ chắc quan hệ cột, nên **chưa đưa các mức tiền cụ thể vào chỉ mục**. Không có đủ 5 Điều để lấy mẫu; đã kiểm tra cả 2 Điều và sự hiện diện Phụ lục I–II. Sau mục này đã publish **193 file**, `test_corpus.py` **12 passed**.
- **KSCS, QĐ 7737/QĐ-ĐHBK ngày 29/07/2024:** [PDF gốc HUST](https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_QDQC/Hoctap/03_%20Quy%20%C4%91%E1%BB%8Bnh%20%C4%91%C3%A0o%20t%E1%BA%A1o%20KS%20180%20TC_signed.pdf), nguồn `S078`. Script `scripts/import_kscs_7737.py` nhập đủ 2/2 Điều của quyết định, đưa ba trang quy định ban hành kèm vào Điều 1. PDF chỉ có 2 Điều nên kiểm tra cả 2/2, gồm toàn bộ token số trong phần Điều; không thể lấy mẫu 5 Điều. Phụ lục có bảng và dòng trích xuất văn bản cần đối chiếu trực quan thêm trước khi suy diễn quan hệ ô. Số QĐ và ngày được đối chiếu với [quyết định KSCS 2025 của HUST](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_KSCS/13306_Q%C4%90-%C4%90HBK.pdf) viện dẫn QĐ 7737. Sau mục này đã publish **200 file**, `test_corpus.py` **12 passed**.

### Cần xác nhận hiệu lực

- **QĐ 3258/QĐ-ĐHBK-CTSV năm 2022 về học bổng KKHT:** đã tìm trên 9 trang danh mục quy định ĐTĐH, sổ tay CTSV và thông báo xét học bổng 2025–2026; đến 14/11/2026 chưa tìm thấy văn bản thay thế có toàn văn trên các trang đó. PDF hiện có cần OCR, chưa đưa vào chỉ mục. Không kết luận QĐ 3258 vẫn còn hiệu lực.
- **Quy chế CTSV 2026 và quy định kỷ luật riêng:** trang CTSV dẫn Google Drive; chưa tìm thấy bản toàn văn cùng số QĐ trên `*.hust.edu.vn`, chưa nhập. 
- **Rèn luyện chính quy 2026:** trang CTSV dẫn Google Drive; chưa tìm thấy PDF toàn văn trên `*.hust.edu.vn`, chưa nhập. 
- **Ngoại ngữ K71 năm 2026:** [PDF HUST](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_QDQC/Hoctap/00_%20Quy%20%C4%91%E1%BB%8Bnh%20ngo%E1%BA%A1i%20ng%E1%BB%AF%20K71_final_%C4%91%C3%A3%20k%C3%BD.pdf) đọc được, kể cả phụ lục; ô số QĐ trong bản PDF HUST hiển thị trống. Chưa nhập vì tiêu đề section cần số quyết định đã xác minh. Bản PDF K70 chỉ áp dụng theo phạm vi của chính nó và quy định chuyển tiếp ở Điều 7.
- **QĐ 7737/QĐ-ĐHBK năm 2024 về KSCS:** ban hành năm 2024; tính đến ngày 2026-11-14 chưa tìm thấy văn bản thay thế trên danh mục quy chế ĐTĐH, sổ tay CTSV và trang KSCS. Đã nhập với phạm vi này vì [quyết định KSCS 2025 của HUST](https://ctt.hust.edu.vn/Upload/Nguy%E1%BB%85n%20Qu%E1%BB%91c%20%C4%90%E1%BA%A1t/files/DTDH_KSCS/13306_Q%C4%90-%C4%90HBK.pdf) vẫn viện dẫn QĐ 7737; cần tiếp tục xác nhận hiệu lực với Ban Đào tạo.

### Luật `superseded` và việc cần tiếp tục

- Lượt này **chưa thêm** luật `superseded`: các section ngoại ngữ cũ còn phạm vi K71, hậu kiểm chung hoặc đang ở trạng thái `review`; các section ghi chú KSCS cũ chứa cả QĐ 7737 và thông tin QĐ 13306, QĐ 10714 nên không section nào được QĐ 7737 bao trùm trọn vẹn. Luật loại toàn bộ `S039` của lượt trước vẫn giữ nguyên.
- **GDQP–GDTC:** sổ tay CTSV có mục miễn GDQP-AN dẫn [thông tư liên tịch 2015 lưu tại HUST](https://ctt.hust.edu.vn/Upload/Nguyen%20Quoc%20Dat/files/DTDH_QDQC/Hoctap/01_1%202015%20TT%20Lien%20tich_QD%20danh%20gia%20QP-AN.pdf). Còn cần đọc toàn văn và phân biệt quy định nhà nước với hướng dẫn học bù, hoãn học của HUST. Chưa thấy quy định GDTC hiện hành có đầy đủ miễn, hoãn và học bù trên các trang danh mục đã tra; chưa nhập.
- **BHYT và ký túc xá:** đã thấy [thông báo BHYT 2026 của HUST](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=46597) và [trang hướng dẫn đăng ký KTX của CTSV](https://ctsv.hust.edu.vn/nhap-hoc/thong-tin/48/dang-ky-o-ky-tuc-xa-va-tim-nha-tro). Chưa tìm được toàn văn nội quy KTX và quy định BHYT có cấu trúc Điều áp dụng hiện hành trên các trang đã tra; chưa nhập. Trang `ktx.hust.edu.vn` không trả văn bản đọc được trong lượt này.
- **Việc còn dang dở:** xác minh số QĐ và nhập toàn văn ngoại ngữ K71 cùng phụ lục; tìm bản HUST đọc được của quy chế CTSV 2026, khung rèn luyện, học bổng KKHT, miễn giảm học phí/hỗ trợ; kiểm tra trực quan bảng học phí và KSCS; tiếp tục văn bản GDQP/GDTC, BHYT, KTX, song bằng và chương trình tài năng/Elitech. Với văn bản 2022 học bổng chỉ có ảnh, ghi “cần OCR, chưa đưa vào”.

## Prompt A — snapshot và dọn file nguồn

- Nhánh `data/hust-corpus`, commit snapshot `afda23c`; commit không chứa PDF. Bảy PDF được chuyển sang `data/corpus_sources/<tên văn bản>/`, mỗi thư mục có `meta.json`; `.gitignore` loại PDF và thư mục `pages/`. Đường dẫn trong năm script nhập PDF đã được cập nhật.
- Chạy `.\.venv\Scripts\python.exe -X utf8 scripts/rebuild_input.py` không publish: `active_files: 200`, `active_tokens: 99326`. So tên và SHA-256 của toàn bộ **200/200** file trong `data/input_prepared/` với `input/`: **giống hệt**. Kiểm tra SHA-256 và kích thước của **7/7** PDF với `meta.json`: **khớp**.
- Output test thật từ `.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_corpus`:

  ```text
  ............
  ----------------------------------------------------------------------
  Ran 12 tests in 0.325s

  OK
  ```
- Sau đó chạy `.\.venv\Scripts\python.exe -X utf8 scripts/rebuild_input.py --publish` và `.\.venv\Scripts\python.exe -X utf8 -m unittest tests.test_corpus tests.test_advisory_retrieval tests.test_regulations_pii_boundary`:

  ```text
  ....................
  ----------------------------------------------------------------------
  Ran 20 tests in 0.441s

  OK
  ```

## Prompt C0 và `fee-table-2026` — 14/11/2026

- C0: đã rà soát 28 nhãn eval cũ, ánh xạ 8 nhãn có section ứng viên phù hợp; giữ 20 nhãn chưa đủ chắc chắn ở trạng thái **cần người quyết định**. Quyết định từng nhãn nằm trong `reports/corpus_eval_label_decisions.md`.
- C0: dòng `Áp dụng:` của các Điều thuộc QĐ 5445, 10728, 7737 và 12333 hiện nêu khóa/chương trình theo phạm vi được ghi trong Điều hoặc “không nêu riêng” khi không có phạm vi riêng. Điều 47–48 QĐ 5445 và Điều 7 QĐ 10728 giữ ngoại lệ chuyển tiếp theo từng Điều.
- `fee-table-2026`: đã nhập Phụ lục I–II QĐ 12006/QĐ-ĐHBK từ PDF HUST, gồm học phí đại học chính quy, chương trình đặc biệt, hợp tác quốc tế, TROY, thường xuyên và sau đại học; bảng quy đổi TCHT–TCHP. Phần thạc sĩ/tiến sĩ ở topic `33_sau_dai_hoc`. Nguồn có ô gộp; các mức và hệ số được kiểm tra trên ảnh trang 3–7, ghi tại `data/corpus_sources/qd12006-2026/verify.md`. Metadata dùng `verification: bang_tu_anh`.
- Đã publish 224 file, 111023 token. `fee-table-2026` đã chuyển `imported`, có câu hỏi độ phủ tham chiếu Điều 1 QĐ 12006.
- Cổng `check_corpus_coverage.py` còn **26 requirement P0/P1 `todo` ngoài phạm vi lượt này**; không còn lỗi truy hồi hoặc lỗi định dạng của mục học phí. Các requirement khác giữ nguyên.
- Output test offline thực tế: `......................`, `Ran 22 tests in 0.955s`, `OK` từ `-m unittest tests.test_corpus tests.test_corpus_coverage_gate tests.test_eval_hybrid_regulations tests.test_eval_regulations_model`.

## Lượt sửa bảng QĐ 12006 và nhãn eval — 14/11/2026

- Đã thay bản trích PDF phẳng bằng **14 bảng Markdown** trong 14 section Phụ lục I–II riêng (thêm 2 section Điều quyết định). Số dòng từng mục: I.1 **41**; I.2 **13**; chú thích IPE **2**; I.3 hợp tác quốc tế **9**, ngoại ngữ **10**; I.4 TROY **8**; I.5–6 **5**; II.1 thường xuyên **23**, II.2 **5**; Phụ lục II hệ đại học **8**, thường xuyên **7**; III.1 sau đại học **3**, III.2 **8**, Phụ lục II sau đại học **4**. Tổng **146 dòng**.
- Đã xem ảnh PDF trang 3–7 và ghi đối chiếu từng ô, gồm tên hàng, cột, giá trị, trang và kết quả, trong `data/corpus_sources/qd12006-2026/verify.md`: **343/343 ô khớp**. Bản kiểm ghim SHA-256 của Markdown đã so ảnh. Sáu giá trị mẫu trong unittest: Khoa học máy tính 700, Toán tin 680, KT hóa học 620, Global ICT 900, TROY K71 34 triệu/học kỳ, thực tập tốt nghiệp đại học 2,5 TCHP.
- Đã bổ sung **5 câu hỏi học phí** với nhãn section Phụ lục phù hợp. `evals/corpus_questions.jsonl` hiện có 85 câu hỏi.
- Đã đọc 20 nhãn cũ còn treo ở commit `342b4e8`, đối chiếu câu hỏi với QĐ 5445 và nguồn hiện hành. **20/20 đã ánh xạ, 0 còn treo**; báo cáo từng nhãn và lý do nằm trong `reports/corpus_eval_label_decisions.md`. Các câu trả lời cũ về 28 TC Elitech, rút học phần và buộc thôi học đã sửa theo toàn văn QĐ 5445.
- Publish cuối: **226 file**, **111565 token**; `check_corpus_coverage.py` chỉ còn **26 requirement P0/P1 `todo`** thuộc công việc ngoài lượt sửa này, không còn lỗi truy hồi hay định dạng.
- Output test thật: `............................`, `Ran 28 tests in 1.575s`, `OK` từ `-m unittest tests.test_corpus tests.test_qd12006_tables tests.test_corpus_coverage_gate tests.test_eval_hybrid_regulations tests.test_eval_regulations_model`.

## Lượt ngoại ngữ K70/K71 — 14/11/2026

- **`foreign-appendix-i-k70`:** đã nhập Phụ lục I QĐ 10728/QĐ-ĐHBK thành bảng Markdown 30 dòng, mỗi chương trình/nhóm chương trình một dòng. Đã xem ảnh PDF trang 5 và ghi đối chiếu **90/90 ô** trong `data/corpus_sources/qd10728-2025/verify.md`; 5 giá trị mẫu có unittest. Requirement chuyển `imported` và câu hỏi độ phủ đã trỏ tới section Phụ lục I.
- **`foreign-k71`:** PDF HUST `data/corpus_sources/ngoai-ngu-k71-chua-so/source.pdf` đọc được, nhưng cả ô số/ngày quyết định trên trang quyết định và các phụ lục đều để trống. Tìm trong danh mục quy chế ĐTĐH, trang bài viết K71 và truy vấn trên `*.hust.edu.vn` ngày 14/11/2026 chưa thấy số QĐ xác minh được. Chưa nhập 23 trang phụ lục vào corpus vì heading yêu cầu số quyết định; requirement đặt `blocked` với lý do cụ thể, cần bản chính thức có số QĐ để tiếp tục đối chiếu từng bảng. Không suy đoán số QĐ.
- Publish: **230 file**, **113811 token**. Test offline `-m unittest tests.test_corpus tests.test_qd10728_appendix_i tests.test_corpus_coverage_gate`: `..................`, `Ran 18 tests in 1.022s`, `OK`. Cổng độ phủ còn **24 P0/P1 `todo`** ngoài phạm vi, không có lỗi truy hồi hay định dạng; một requirement K71 `blocked` như trên.

### Đính chính căn cứ K71

- Đã xác nhận file K71 được [trang HUST chính thức](https://ctt.hust.edu.vn/DisplayWeb/DisplayBaiViet?baiviet=51634) dẫn trực tiếp; lưu HTML tại `data/corpus_sources/hd-ngoaingu-k71-2026/source.html`. PDF có chữ ký số, trường `/M` chứa ngày 07/09/2026; số quyết định để trống là cách bản PDF được công bố. **Thiếu số QĐ không còn là lý do chặn.** Đã đổi thư mục nguồn và thêm `linked_from`, `signed_at`, `decision_number_note` vào `meta.json`.
- Mục `foreign-k71` trở lại `todo` vì 23 trang, gồm 20 bảng trích được, chưa được dựng và so từng ô trên ảnh. Không đánh dấu `imported` và không publish phần K71 khi chưa đủ đối chiếu. Trạng thái `blocked` ở đoạn trước đã lỗi thời.
- Bản publish giữ **230 file**, **113811 token**. Output test offline: `.............`, `Ran 13 tests in 1.029s`, `OK` (`tests.test_corpus tests.test_corpus_coverage_gate`). Cổng độ phủ còn 25 requirement P0/P1 `todo`, trong đó có K71; không có lỗi khác.

## K71-a — trang 1–9 PDF ký số

- Đã nhập **2 Điều của Quyết định**, **7 Điều của Quy định** và Phụ lục I–II; nguồn `hd-ngoaingu-k71-2026`, `decision_number: null`, ngày ký số 07/09/2026, `linked_from` trang HUST trong metadata. Phụ lục III–VIII trang 10–23 chưa nhập; requirement `foreign-k71` vẫn `todo` với `progress: K71-a xong (trang 1–9); còn Phụ lục III–VIII (trang 10–23)`.
- Phụ lục I có **34 dòng**, Bảng 2.1 có **10 dòng**. Đã so **302 ô** với ảnh PDF trang 6–9; bảng kiểm từng ô và các thay đổi so với K70 ở `data/corpus_sources/hd-ngoaingu-k71-2026/verify.md`.
- So với K70, Phụ lục I thêm CTĐT Tiếng Hàn Khoa học và Công nghệ, các chương trình Kế toán, Hóa học mỹ phẩm, Khoa học tính toán cho các Hệ thống thông minh; tên nhóm tài năng và Logistics được cập nhật. Bảng 2.1 bỏ cột TOEIC Placement, thêm VEPT, LanguageCert Academic, Oxford Test of English; Bậc 1 được tách thành 1.1/1.2 và một số khoảng điểm ở Bậc 3.1/3.2 thay đổi. Chi tiết từng dòng/ô thay đổi nằm trong `verify.md`.
- Thêm **3 câu hỏi K71-a**. Publish **256 file**, **126613 token**. Output test offline cuối: `.........................`, `Ran 25 tests in 1.004s`, `OK` từ `-m unittest tests.test_corpus tests.test_k71_part_a tests.test_qd10728_appendix_i tests.test_corpus_coverage_gate`. Cổng độ phủ chỉ còn **25 requirement P0/P1 `todo`**, gồm phần K71 chưa hoàn tất; không có lỗi truy hồi hoặc định dạng.

## Lượt 2 — Quy chế công tác sinh viên, khung kỷ luật, rèn luyện (14/11/2026)

Các đoạn trước ghi "chưa nhập" Quy chế CTSV 2026, khung kỷ luật và rèn luyện chính quy 2026 (mục "Danh mục văn bản tìm thấy" và "Lượt bổ sung ngày 14/11/2026") **đã lỗi thời**: theo quyết định đã chốt, file Google Drive được dẫn trực tiếp từ trang `ctsv.hust.edu.vn` được chấp nhận (`linked_from` + `linked_from.html`).

| Requirement | source_id | Nội dung đã nhập | Đối chiếu |
|---|---|---|---|
| `student-affairs-2026` | `qd10370-2026` | Quyết định Điều 1–2; Quy chế Chương I–VIII, **Điều 1–52**, rải vào 11 topic | Toàn văn khớp lớp text PDF; đọc trực tiếp Điều 23, 30–34, 52 |
| `discipline-frame` | `hd-khung-ky-luat-2026` | Quyết định Điều 1–2; bảng **4 nhóm, 31 hành vi** | **217 ô** so ảnh trang 2–6 |
| `conduct-score` | `hd-ren-luyen-2026` | Quyết định Điều 1–3; Quy định **Điều 1–15**; Phụ lục 1 khung điểm TC1–TC5 | **15 + 308 ô** so ảnh trang 3, 8–10 |

- **Số QĐ 10370/QĐ-ĐHBK ngày 23/8/2026**: PDF Quy chế để trống số; số này được hai văn bản ký số còn lại viện dẫn trong phần căn cứ, và chữ ký số trang 1 có mốc 23/08/2026. Khung kỷ luật và rèn luyện không có số → `hd-…`; rèn luyện ký số ngày 08/09/2026; khung kỷ luật ký số 27–28/08/2026 (`issued_on: null`).
- **Quy chế mới thay thế** QĐ 2727/QĐ-ĐHBK ngày 13/3/2025 (Điều 52). Quy định rèn luyện làm hết hiệu lực các quy định trước về đánh giá rèn luyện (Điều 15).
- **Lỗi dấu tiếng Việt** trong lớp text PDF rèn luyện (89 chỗ, ví dụ "luyêṇ", "đôṇ g", "bô ̣quản") được sửa bằng `scripts/importers/_vn_pdf.py::repair_vietnamese`, kiểm chứng bất biến ký tự, không còn dấu rời, từ mới đều có trong kho; chi tiết ở `verify.md`.
- **Luật `superseded` mới** trong `exclusion()`:
  - S043 `quy_dinh_ky_luat.md`: "Các mức xử lý kỷ luật (tăng dần)", "Quy trình giải trình và khiếu nại", "Đơn vị tiếp nhận và thời hạn xử lý". Mâu thuẫn với quy chế mới: buộc thôi học do "cảnh báo học tập quá số lần" (thuộc Quy chế đào tạo, không phải kỷ luật), hạn giải trình 05–07 ngày và hạn khiếu nại 15–30 ngày (không có trong Điều 31, 34), "Phòng CTSV" (nay là Ban CTSV).
  - S034 `minh_chung_ren_luyen_va_xu_ly_khieu_nai.md`: "6. Một số nhóm hoạt động…" (thay bằng Phụ lục 1).
- **Eval**: `kl001`, `kl002` trong `evals/regulations/real.jsonl` từng lấy đáp án mẫu từ S043; đã đổi sang Điều 30, 31, 34 `qd10370-2026` — **cần người duyệt**. `evals/corpus_questions.jsonl`: điền 4 câu `gap`, thêm 8 câu (tổng 102), tất cả đạt top-5.
- Topic `14_ky_luat` đổi tiêu đề thành "Khen thưởng, kỷ luật và liêm chính học thuật" vì nay chứa Điều 26–29 về khen thưởng; 26 file topic này chỉ đổi dòng tiêu đề.
- Publish **387 file**, **192506 token** (trước: 286 file). Thêm 103 file của 3 nguồn mới; đổi 27 file (26 do tiêu đề topic 14, 1 do loại mục S034); bỏ 2 file `thamkhao` do ghi chú S043/S034 ngắn lại.
- Test offline: `-m unittest discover -s tests` → `Ran 415 tests`, chỉ còn 29 lỗi import `pytest` có từ trước. Cổng độ phủ: chỉ còn **21 requirement P0/P1 `todo`**; không lỗi truy hồi/định dạng.

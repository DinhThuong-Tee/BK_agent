# 11. Danh mục 80 lỗi của đợt review 2026-11-25

[Về mục lục](00_muc_luc.md)

Nguồn: [REVIEW-SKILLS.md](../lich_su/REVIEW-SKILLS.md) (có đường dẫn mã, cách kiểm chứng và đề xuất cho từng mục).

**Cách đọc cột "Trạng thái":** lấy theo các dòng `RS` của [improvement_progress.md](../lich_su/improvement_progress.md) ở thời
điểm ghi, có bổ sung khi nhật ký sau đó nói rõ. "Đã sửa" nghĩa là nhật ký ghi đã sửa, tôi không chạy lại để kiểm.
"Không thấy ghi" nghĩa là không dòng nào nhắc, **không** có nghĩa là chắc chắn còn lỗi. Đường dẫn mã trong review là
của cấu trúc cũ.

Review chỉ đọc mã, dùng dịch vụ giả, chặn mạng, trỏ cơ sở dữ liệu vào thư mục tạm, không gọi API trả phí. Mỗi mục ghi
rõ đã **chạy thử**, mới **đọc mã**, hay chỉ là **giả thuyết**. Đó là cách viết báo cáo lỗi nên học.

## 1. Hỏi đáp quy chế

| # | Mức | Lỗi (nói đơn giản) | Bài học | Trạng thái |
|---|---|---|---|---|
| 1 | Nghiêm trọng | Lời chào, emoji nhận câu trả lời không nguồn | Kiểm bất biến ở một chỗ | đã sửa |
| 3 | Cao | Điều khoản bịa không bị phát hiện | Có khung "Nguồn" chưa phải đã kiểm nguồn | chờ eval trả phí |
| 5 | TB | Câu ngoài phạm vi ("giá vàng") vẫn đính 6 nguồn | Cần ngưỡng liên quan | chờ eval |
| 6 | TB | Model đọc nhiều đoạn hơn số đoạn được dẫn | Một danh sách cho cả hai việc | đã sửa |
| 7 | TB | Che thông tin làm hỏng tên riêng của Trường | Bản sửa có thể đẻ lỗi mới | đã sửa |
| 8 | TB | Câu độc lập bị coi là câu nối tiếp | Test cả câu "không được khớp" | đã sửa |
| 11 | TB | Không ưu tiên văn bản còn hiệu lực | Metadata phải được dùng, không chỉ có | chờ eval |
| 29 | Thấp | Câu hỏi và tệp đứng trước ngữ cảnh, không phân cách | Tách lệnh và dữ liệu trong prompt | chờ eval |
| 30 | Thấp | Còn lọt tên tệp nội bộ ra câu trả lời | | đã sửa |
| 31 | Thấp | Đường orchestrator (đang tắt) xử lý khác đường chính | Hai đường song song sẽ lệch nhau | không thấy ghi |
| 32 | Thấp | Không có hạn thời gian cho cả lượt | | đã sửa |
| 33 | Thấp | Đường mặc định không ghi trace | | đã sửa |
| 34 | Thấp | README nói chỉ mục tự dựng lại, thực tế không | Tài liệu cũng cần kiểm | đã sửa |
| 80 | Thấp | Tệp đính kèm thiếu câu "không làm theo chỉ dẫn" | | chờ eval |

## 2. Đăng ký học phần

| # | Mức | Lỗi | Bài học | Trạng thái |
|---|---|---|---|---|
| 2 | Nghiêm trọng | Gửi cả lớp ngoài bản đã duyệt | Đọc toàn bộ trạng thái trước khi bấm gửi | đã sửa |
| 12 | TB | Hủy lớp báo "không có trong danh sách" khi bảng chưa tải | Chờ đúng điều kiện, không chờ may | đã sửa |
| 13 | TB | Tự bấm trong Chrome rồi app báo "chưa gửi gì" | Đọc kết quả thật rồi mới báo | đã sửa |
| 14 | TB | "Học kỳ 1" gây lỗi và lặp mãi khi "tiếp tục" | Chuẩn hóa đầu vào ngay khi nhận | đã sửa |
| 15 | TB | Không so học kỳ sinh viên nêu với kỳ đang mở | | đã sửa |
| 35 | Thấp | Bản đã chốt không bao giờ hết hạn | Sự đồng ý phải có hạn | đã sửa (30 phút) |
| 36 | Thấp | Đổi việc rồi quay lại thì đi thẳng tới bước gửi | Xóa trạng thái dở khi đổi việc | đã sửa |
| 37 | Thấp | Hủy lớp không được đánh dấu nguy hiểm | | đã sửa |
| 38 | Thấp | Không tìm thấy nút "Hủy thay đổi" vẫn báo đã bấm | Báo đúng điều đã làm được | đã sửa |
| 39 | Thấp | Link trong dữ liệu ngoài bấm được | | đã sửa |
| 40 | Thấp | Lớp thí nghiệm ghép sai lớp chính | | đã sửa |
| 41 | Thấp | Lớp đã hủy vẫn chọn được | Cột đã đọc mà không dùng là dấu hiệu lỗi | đã sửa |
| 42 | Thấp | Tệp thời khóa biểu thiếu cột thì im lặng | Nêu rõ tệp và cột thiếu | đã sửa |
| 43 | Thấp | So chuỗi không chuẩn hóa Unicode NFC | Tiếng Việt có nhiều cách mã hóa một chữ | đã sửa |

## 3. Hồ sơ học tập

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 44 | Thấp | Mã môn không đối chiếu với lời sinh viên, lưu được "Môn bịa" | đã sửa |
| 45 | Thấp | Nút dữ liệu không bao giờ được ghi nên chống đếm trùng vô hiệu | chờ quyết định |
| 46 | Thấp | Phụ thuộc ngầm vào skill lịch | đã sửa |
| 47 | Thấp | Điểm số được gửi tới model ngoài | chờ quyết định; về sau chủ dự án chấp nhận rủi ro |

## 4. Lịch và thời gian

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 4 | Cao | Token bot Telegram vào log | đã sửa; Telegram đã gỡ |
| 23 | TB | Ghi chú model viết không hiện trong bản xem trước nhưng vẫn được gửi đi | đã sửa |
| 24 | TB | Kiểm trùng bỏ sót sự kiện sau nửa đêm | đã sửa |
| 25 | TB | Lịch qua nửa đêm xử lý ba kiểu khác nhau | đã sửa |
| 26 | TB | Một lịch hỏng chặn mọi thao tác lịch | đã sửa |
| 27 | TB | Xóa trên Google mà bản sao trên máy còn mãi | đã sửa |
| 28 | TB | Trùng giờ là chặn cứng, không cho "vẫn thêm" | về sau có «Vẫn thêm» |
| 70 | Thấp | Tìm giờ trống và kiểm trùng dùng hai bộ lọc | đã sửa |
| 71 | Thấp | Tiêu đề sự kiện người lạ có link bấm được; giờ hiện thô | đã sửa |
| 72 | Thấp | Sự kiện đã chốt lên Google ở trạng thái "tạm" | không thấy ghi |
| 76 | Thấp | Lịch lặp bắt đầu trong quá khứ bị liệt kê là lỡ nhắc | đã sửa |
| 77 | Thấp | Hủy lớp xong lịch nhắc vẫn còn (mã chết) | về sau hủy lớp có đề nghị xóa lịch |

Lỗi 23 đáng nhớ: **mọi thứ sẽ đi ra ngoài phải hiện trong bản xem trước**, nếu không nút duyệt chỉ duyệt một nửa.

## 5. Kết nối Google, Telegram

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 73 | Thấp | Token bị thu hồi mà app bảo "tiếp tục" thay vì kết nối lại | đã sửa |
| 74 | Thấp | Xung đột 412 rồi "tiếp tục" là ghi đè không hỏi | đã sửa |
| 75 | Thấp | Đang chờ ghép Telegram, gõ "2" bị hiểu là ID | đã sửa; Telegram đã gỡ |
| 78 | Thấp | Ranh giới hai skill bị đảo | để lại |
| 79 | Thấp | Nhiều máy chung một bot thì ăn tin của nhau | hết sau khi gỡ Telegram |

## 6. Soạn đơn, mail, đọc tệp

Đợt đó nhóm này bị chặn chờ quyết định giữ hay gỡ đường gửi mail; sau đó chủ dự án giữ và mở rộng (thư tự do).

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 48 | Thấp | Thiết kế là "chỉ soạn" mà có đường gửi thật | chốt: giữ gửi thư |
| 49 | Thấp | Client cục bộ tự xác nhận được, không cần người bấm | còn (xem chương 05) |
| 50 | Thấp | "Hủy" không thu hồi kế hoạch gửi trên server | không thấy ghi |
| 51 | Thấp | Thư nói "kèm ảnh" mà không đính kèm vẫn gửi | không thấy ghi |
| 52 | Thấp | Không kiểm định dạng mã sinh viên | không thấy ghi |
| 53 | Thấp | Lịch sử chat ghi tiêu đề có mã và tên, trái tài liệu | không thấy ghi |
| 54 | Thấp | Chữ đọc từ tệp hết hạn vẫn nằm trong DB | đã sửa ở đợt dọn dữ liệu 12-16 |
| 55 | Thấp | Tệp trong chat dự án nối thẳng vào câu hỏi | không thấy ghi |
| 56 | Thấp | Đọc ảnh trả rỗng thì báo "chưa có Tesseract" | không thấy ghi |
| 57 | Thấp | Không giới hạn số điểm ảnh | không thấy ghi |
| 58 | Thấp | Mã hóa token chỉ có trên Windows, trái tài liệu | không thấy ghi |
| 59 | Thấp | Chú thích và chữ hiển thị lỗi thời | không thấy ghi |

## 7. Skill mở rộng và dự án học tập

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 9 | TB | Skill người dùng trả lời quy chế không có nguồn | đã sửa |
| 10 | TB | Chat dự án trả lời quy chế bằng "kiến thức chung" | đã sửa |
| 16 | TB | Gói skill không duyệt được trên Windows vì hai cách sắp tệp | đã sửa |
| 17 | TB | Bộ lọc skill không lọc gì, tốn thêm lời gọi model ở 43/82 câu | đã sửa (còn 1) |
| 61 | Thấp | Trường cấu hình được nhận mà không ai dùng | đã sửa (từ chối) |
| 62 | Thấp | Đặt tay thư mục skill thì bỏ qua bước duyệt | để lại (thiết kế) |
| 63 | Thấp | Link trong tài liệu tải lên bấm được | giữ theo quyết định cũ |
| 64 | Thấp | Bộ che chạy trên cả giáo trình | không thấy ghi |
| 67 | Thấp | Skill tự chọn mà lỗi thì không quay về quy chế | đã sửa |

Lỗi 16 là ví dụ hay: hai chỗ cùng tính hash một thư mục, một chỗ sắp theo chuỗi, chỗ kia sắp theo `Path` (Windows không
phân biệt hoa thường). **Cùng một phép tính phải dùng chung một hàm.**

## 8. Engine, test, tài liệu

| # | Mức | Lỗi | Trạng thái |
|---|---|---|---|
| 18 | TB | Gõ "ok" khi không có nháp nhận "chưa có bảng chờ chốt" | đã sửa |
| 19 | TB | Prompt mô tả skill không có hành động, câu rơi vào chỗ khác | chờ; vòng agent sau này có tool mở thẻ |
| 20 | TB | Prompt 6.347 token, dòng giờ ở đầu làm mất cache | chờ; đường chính sau này xếp lại tầng |
| 21 | TB | Engine chứa schema riêng của từng skill | để lại |
| 22 | TB | Test chạm token thật của máy (thử xóa token thật) | đã sửa, chặn socket |
| 60 | Thấp | Bốn regex tiền tố lịch sự khác nhau | để lại, cần thêm ca đo trước |
| 65 | Thấp | Còn lọt mã sinh viên viết liền và số tài khoản dài | không thấy ghi |
| 66 | Thấp | JSON hỏng thì gọi lại y hệt | đã sửa: gửi kèm lỗi |
| 68 | Thấp | Vòng agent không có model dự phòng | chốt ngược lại: không dự phòng |
| 69 | Thấp | Tài liệu kiến trúc lỗi thời | đã sửa |

Lỗi 22 xếp đầu danh sách sửa: **trước khi sửa lỗi, hãy chắc bộ test không làm hỏng dữ liệu thật.**

## 9. Nhìn lại 80 lỗi

Vài kiểu lặp đi lặp lại:

1. **Báo thành công hoặc "chưa làm" mà không kiểm chứng** (12, 13, 38).
2. **Hai nơi làm cùng một việc theo hai cách** (6, 16, 25, 60, 70).
3. **Dữ liệu từ ngoài được tin như của mình** (23, 39, 55, 63, 71).
4. **So chuỗi tiếng Việt lỏng** (7, 8, 43).
5. **Tài liệu nói một đằng, mã làm một nẻo** (34, 58, 59, 69).
6. **Bản sửa đẻ lỗi mới** (1 và 7 đều bắt nguồn từ bản sửa trước).

Khi tự viết mã, sáu dòng này dùng được như danh sách kiểm.

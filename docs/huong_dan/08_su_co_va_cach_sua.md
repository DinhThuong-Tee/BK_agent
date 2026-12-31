# 08. Nhật ký sự cố: triệu chứng, nguyên nhân, cách sửa, bài học

[Về mục lục](00_muc_luc.md)

Đây là chương nên đọc kỹ nhất nếu bạn muốn học nghề. Các sự cố lấy từ hồ sơ trong repo; mã `#n` là số trong
[REVIEW-SKILLS.md](../lich_su/REVIEW-SKILLS.md), `H/M` là số trong [agent-review.md](../lich_su/agent-review.md).

## 1. Cách dự án tìm ra lỗi

| Cách | Tìm được loại lỗi gì |
|---|---|
| Test tự động | hồi quy: đang đúng thành sai |
| Review toàn bộ (đọc mã, viết script thử với dịch vụ giả) | 80 vấn đề: 2 Nghiêm trọng, 2 Cao, 24 Trung bình, 52 Thấp |
| Chạy kịch bản tay với model thật | lịch lặp sai thứ, OCR, hồ sơ |
| Eval số lượng lớn | GraphRAG hỏng, phạm vi khóa bị mất, người nhận mail trống |
| Đọc trace | trace mất gốc, bước lỗi không tới được model |

Test xanh **không** có nghĩa là hết lỗi: lúc review tìm ra 80 vấn đề, 1.498 test đều đạt.

## 2. Sự cố mức nghiêm trọng

### 2.1. Trả lời quy chế không có nguồn (#1)

- **Triệu chứng:** gõ "ok", emoji, "thanks bro" lại nhận một đoạn quy chế không trích dẫn, sau 20 giây.
- **Nguyên nhân:** BM25 rỗng nhưng bộ định tuyến vẫn gọi GraphRAG; kết quả GraphRAG đủ để vượt cổng "có dữ liệu". Một bản
  sửa trước đó chỉ sửa một nửa. Thêm lỗi tách chuỗi: `.strip()` làm mất ký tự mà chỗ khác dùng để cắt.
- **Sửa:** bắt buộc có đoạn BM25; BM25 rỗng thì không gọi GraphRAG; chặn chào hỏi từ trước.
- **Bài học:** bất biến quan trọng ("phải có nguồn") cần được kiểm ở **một chỗ**, không suy ra từ cờ khác.

### 2.2. Gửi nhầm lớp lên cổng đăng ký (#2)

Xem chương 05 mục 4.

### 2.3. Token lọt vào log (#4)

Xem chương 05 mục 7.

## 3. Sự cố của vòng agent

| Mã | Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|---|
| H1 | đăng nhập cổng chậm, đọc được điểm rồi báo chạm giới hạn | lượt có 120 s, tool được chờ đăng nhập tới đúng 120 s; kiểm giờ trước khi soạn câu trả lời | chạm trần mà có dữ liệu thì vẫn trả lời |
| H2 | 15% câu quy chế chậm thêm khoảng 35 s | GraphRAG hỏng âm thầm | tắt, dựng lại vector, bật lại |
| H3 | một lỗi thoáng qua làm hỏng cả lượt | không thử lại | gọi lại một lần; sửa JSON một lần |
| M1 | 8 lần đọc mà không có câu trả lời | hết bước thì bỏ | trả lời từ dữ liệu đã có |
| — | model quên kết quả ở bước 7 | trace giữ 6, trần 8 | giữ 20, gập kết quả cũ |
| — | model đáp "không có lỗi" khi tool lỗi | bước lỗi không được chuyển tiếp | `failed_calls` |
| — | hỏi tiếp thì đọc lại từ đầu | mỗi câu một trace rỗng | `read_cache` |
| — | bảng điểm mất cột | model chép dữ liệu | code in nguyên bảng |
| — | chọn skill chỉ đạt 69% lần đo đầu | ba skill chưa có tool cho agent | thêm tool |
| — | người nhận mail để trống | model chỉ thấy dấu che email | tool điền lại địa chỉ sinh viên đã ghi |
| — | không dời được lịch gọi theo tên | xóa tìm theo tên được, sửa thì không | dùng cùng cách tìm |

## 4. Sự cố lịch và thời gian

Thời gian là nguồn lỗi bất tận.

| Triệu chứng | Sửa |
|---|---|
| Lịch hằng tuần lệch thứ so với điều sinh viên viết | theo đúng thứ đã viết |
| Sự kiện qua nửa đêm xử lý không nhất quán | một quy tắc chung (tối đa 12 giờ) |
| Model tính sai "thứ Năm tuần sau là ngày nào" | prompt ghi thứ của từng ngày tới hết tuần sau |
| Một lịch hỏng làm cả danh sách lỗi | bỏ qua và nêu tên lịch hỏng |
| Đã đủ ngày giờ mà model vẫn hỏi thêm | luật: có ngày hoặc giờ thì lập nháp ngay |
| Bốn chỗ tự viết luật lặp tuần khác nhau | gom vào `timeutil` |
| Mất mạng bị báo là hết phiên Google | tách `GoogleUnreachable`, giữ bản nháp |

## 5. Sự cố tiếng Việt

| Triệu chứng | Nguyên nhân | Sửa |
|---|---|---|
| "đơn giản", "dọn phòng" bị hiểu là làm đơn | bỏ dấu làm đơn/đón/dọn trùng nhau | đổi tên trước khi bỏ dấu |
| "hạn" khớp trong "hạnh kiểm" | so chuỗi con | so theo nguyên từ |
| "Điều 2" trúng "Điều 20" trong chấm eval | như trên | so nguyên từ |
| Bỏ dấu biến "đ" mất | chuẩn hóa thiếu bước đ → d | một hàm `fold` dùng chung |
| Lỗi in tiếng Việt qua pipe Windows | bảng mã mặc định | `-X utf8` |
| PDF tách rời dấu thanh | lớp chữ của PDF | hàm sửa và kiểm |

## 6. Sự cố dịch vụ ngoài

| Sự cố | Ứng phó |
|---|---|
| Nhà bán lại API mất hết kênh (15/11/2026) | đổi nhà cung cấp, giữ bản cấu hình cũ |
| Model embedding ngừng bán | dựng lại kho vector |
| Cổng `ctt.hust.edu.vn` đóng | ghi `url_moved`, bảng thay link |
| Người bán bỏ qua tùy chọn tắt "thinking" | thử người bán trước khi đổi |
| Tên model có tiền tố người bán làm nhận diện DeepSeek sai | so cả id có tiền tố |

**Bài học:** phụ thuộc bên ngoài **sẽ** đổi. Thiết kế sao cho đổi được bằng cấu hình và hỏng một phần vẫn chạy.

## 7. Sự cố quy trình làm việc

| Sự cố | Cách xử lý |
|---|---|
| Nhiều thay đổi chưa commit lẫn nhiều chủ đề | chia thành commit theo chủ đề, tách tới từng khối dòng, chạy test từng commit |
| Hai phiên cùng sửa một cây mã | chỉ commit phần mình, không `git stash` đè việc người khác |
| Tài liệu lệch mã | test cấm nhắc lệnh đã bỏ; review định kỳ |
| Eval của chính công cụ đo bị sai (lịch lặp thiếu `BYDAY`) | sửa bộ đo, chạy lại, giữ dòng cũ riêng |

Dòng cuối quan trọng: **khi kết quả lạ, nghi cả thước đo**.

## 8. Mẫu gỡ lỗi rút ra

1. Tái hiện bằng dữ liệu tạm và dịch vụ giả.
2. Viết test **đỏ** trên code cũ.
3. Sửa ở gốc, không vá ở ngọn.
4. Tìm chỗ khác cùng kiểu lỗi (lỗi trả lời không nguồn đã tái phát vì lần đầu chỉ sửa một đường).
5. Ghi lại: triệu chứng, nguyên nhân, cách sửa, commit, điều **chưa** kiểm.

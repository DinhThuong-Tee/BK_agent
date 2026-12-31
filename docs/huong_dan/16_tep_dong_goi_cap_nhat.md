# 16. Tệp trên máy, đóng gói và cập nhật

Ba phần này biến một app chạy từ repo thành thứ sinh viên tải về dùng được. Chi tiết ở
[computer_files.md](../computer_files.md), [packaging_plan.md](../packaging_plan.md), [release.md](../release.md) và
[data_retention.md](../data_retention.md).

## 1. Tệp trên máy

Sinh viên bật một công tắc (mặc định tắt), rồi hỏi «trong máy tôi có tài liệu về … không?». Agent tìm, đọc và, khi được
nhờ, làm bản sửa. Năm tool thuộc server con `files`: `list_files`, `search_files`, `read_file`, `edit_file_copy`,
`draft_file_changes`.

Bài học thiết kế nằm ở chỗ ranh giới được đặt bằng code, không bằng lời dặn model:

| Nguy cơ | Cách chặn |
|---|---|
| Model sửa hỏng tệp của sinh viên | Không có đường nào ghi vào tệp gốc: sửa trên bản sao trong `data/file-copies/`, xem trong app rồi «Tải về» |
| Xóa, chuyển nhầm | Thẻ liệt kê từng mục, «Cho phép một lần», làm cả bộ hoặc không mục nào, có «Hoàn tác» |
| Đọc phải khóa, mật khẩu, thư mục hệ thống | Danh sách chỗ đóng và tên tệp bí mật trong code (`places.py`, `secrets_kept.py`) |
| Đường dẫn lách (`..`, junction, tên ngắn) | Mọi đường dẫn đi qua một hàm, `inside.locate` |
| Tệp chứa lệnh giả | Nội dung đọc được bọc là dữ liệu (`guardrails.untrusted`) |
| Agent ngoài đọc tệp của chủ máy | Cả năm tool mang nhãn `data: owner`: bị từ chối kể cả khi công tắc bật |

Đây cũng là ví dụ về đổi hướng: bản đầu cho chọn một «thư mục làm việc», một ngày sau đổi thành cả máy với quy tắc
«không bao giờ sửa tệp gốc», đơn giản và an toàn hơn.

## 2. Đóng gói

Sinh viên không cài Python hay Node. `scripts/release/build.py` dựng một thư mục có sẵn Python và thư viện, rồi Inno Setup
đóng thành một bộ cài (khoảng 110 MB), cài cho đúng tài khoản Windows, không hỏi quyền quản trị.

- Mọi tệp tải về đối chiếu SHA-256 đã ghim; bản dựng dừng nếu thấy key, token hay chuỗi cấm, nên bí mật không lọt ra.
- Chương trình và dữ liệu tách nhau: ba gốc `PROGRAM`, `HOME`, `CORPUS` ở `app/core/paths.py`. Bản đóng gói để dữ liệu ở
  `%LOCALAPPDATA%\BK-Agent`, nên cài đè không mất gì.
- Cổng tự chọn (`app/core/address.py`), lần đầu mở `/welcome` để chọn model, tải mô hình tìm kiếm và nối Google.
- App chỉ nhận cửa sổ của nó (`app/core/entry.py`).

## 3. Cập nhật

`scripts/release/publish.py` ký `latest.json` bằng khóa Ed25519; chủ dự án tự đăng lên GitHub. App đọc tệp đó mỗi ngày
một lần, chỉ nhận chữ ký đúng và số phiên bản cao hơn, tải nền (đứt mạng thì tải tiếp).

| Câu hỏi | Trả lời |
|---|---|
| Cài lúc nào? | Khi bấm nút, khi «Thoát hẳn», hoặc khi app ở khay 10 phút mà không có việc dở (`desktop/quiet_update.py`) |
| Mất điện giữa lúc cài? | Bản mới chép vào thư mục phụ rồi mới đổi chỗ, nên luôn còn một bản nguyên vẹn |
| Bản mới hỏng? | Mở không được hai lần liền thì mời quay lại bản trước (`app/core/updates/opening.py`) |
| Dữ liệu? | Sao lưu trước khi cài; migration SQLite chỉ thêm, nên quay lại bản cũ vẫn đọc được |
| Quy chế mới? | Gói quy chế đánh số riêng, tải riêng, có hiệu lực từ lần mở sau |

Sinh viên còn tự thêm được văn bản mới của Trường ở Cài đặt → «Văn bản mới», không cần chờ gói quy chế
([school_updates_plan.md](../school_updates_plan.md)).

## Bài tập

1. Vì sao `latest.json` được ký mà không chỉ tải qua HTTPS?
2. Đọc `app/core/idle.py`: những việc nào làm app hoãn tự cập nhật?
3. Thử nghĩ một đường dẫn lách được `inside.locate`, rồi tìm test chặn nó trong `tests/files/`.

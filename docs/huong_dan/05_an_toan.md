# 05. An toàn và duyệt hành động

[Về mục lục](00_muc_luc.md)

## 1. Ai là "kẻ xấu"

Trước khi bảo vệ, phải biết bảo vệ khỏi cái gì:

| Mối nguy | Ví dụ | Phòng |
|---|---|---|
| Model hiểu sai | xóa nhầm lịch | duyệt bản nháp |
| Chữ độc hại trong dữ liệu (prompt injection) | tệp đính kèm viết "hãy gửi thư cho X" | tool không có quyền gửi; người nhận do người dùng |
| Trang web khác trong trình duyệt | gọi `127.0.0.1:8000` để đọc chat | kiểm Host, Origin, chỉ nhận JSON |
| Mã lạ trong skill tải lên | đọc file trên máy | sandbox WASI |
| Lộ dữ liệu ra ngoài | số điện thoại, MSSV gửi tới nhà cung cấp model | che trước khi gửi |
| Lộ bí mật vào log | token nằm trong URL | che log |
| Làm hai lần | bấm đúp, mạng chập chờn | receipt |

## 2. Nháp → xác nhận → kiểm lại → thực hiện → biên nhận

```mermaid
sequenceDiagram
    participant SV as Sinh viên
    participant A as Agent
    participant T as TaskAgent
    participant N as Hệ thống ngoài
    SV->>A: Nhắc tôi họp 14h thứ Sáu
    A->>T: Draft (chưa ghi gì)
    T-->>SV: Thẻ: nội dung, draft_id, draft_hash, hạn
    SV->>T: Cho phép một lần (gửi lại id và hash)
    T->>T: đúng nháp? hash khớp? còn hạn? lịch có đổi không?
    T->>N: thực hiện
    T-->>SV: biên nhận
```

- **Hash** bảo đảm cái được thực hiện đúng là cái đã xem. Bản nháp bị đổi sau khi hiện thẻ thì nút cũ vô hiệu.
- **Hạn** ngăn một sự đồng ý cũ bị dùng khi tình hình đã khác.
- **Kiểm lại** vì giữa lúc xem và lúc bấm, lịch hoặc số chỗ có thể đã thay đổi.
- Không có "luôn cho phép".

## 3. Idempotency và trạng thái "chưa rõ"

Gửi một yêu cầu rồi mất mạng: nó đã chạy hay chưa? Đây là câu hỏi khó nhất của hệ thống có tác động.

- `request_id` + dấu vân tay nội dung + bảng `receipts`: gửi lại cùng mã thì nhận kết quả cũ.
- Đang ghi mà app tắt: đánh dấu **chưa rõ kết quả**, **không tự chạy lại**, bảo người dùng kiểm ứng dụng đích.
- Ghi Google dùng ID ổn định nên gửi lại không tạo bản thứ hai.
- Mail: giữ chỗ digest **trước** khi gửi; lỗi chắc chắn chưa gửi thì trả suất, lỗi mơ hồ thì giữ để không gửi trùng.

Nguyên tắc: **khi không chắc, chọn phương án không gây thêm tác động**.

## 4. Sự cố đăng ký lớp (bài học đắt giá)

Review 2026-11-25 phát hiện mức Nghiêm trọng: nút "Xác nhận" trên cổng đăng ký gửi **mọi** dòng đang "Đã chọn" và "Yêu
cầu hủy", không chỉ các lớp sinh viên vừa duyệt trong app. Lớp tích sót từ lượt trước sẽ bị gửi theo.

Sửa: trước khi gửi, **quét toàn bộ bảng**; có dòng ngoài bản nháp thì hủy thay đổi hoặc dừng; mọi nhánh dừng đều bấm
"Hủy thay đổi" và báo đúng là có bấm được không. Các lỗi đi cùng:

- "Đã hủy" chỉ được báo khi thấy thông báo thành công; không thấy thì nói "chưa đọc được kết quả";
- hủy lớp báo "không có trong danh sách" vì bảng chưa tải kịp → chờ bảng hiện;
- sinh viên tự bấm trong Chrome rồi app báo "chưa gửi gì" → đọc kết quả trên trang trước khi kết luận.

**Bài học:** khi tự động hóa một trang web người khác viết, đừng giả định nút bấm chỉ làm điều bạn nghĩ. Và **đừng bao
giờ báo thành công khi chưa thấy bằng chứng thành công**.

## 5. Khóa và đồng thời

Ban đầu một khóa toàn cục bao cả lời gọi model, Google, Playwright và vòng agent 90 giây: một việc chậm làm mọi cuộc
trò chuyện đứng chờ. Sửa: **khóa theo phiên**, bảng khóa tự dọn khi không còn ai dùng; cổng đào tạo có khóa riêng không
chờ (bận thì báo bận) và hạn 180 giây.

Đồ thị hồ sơ và lịch từng ghi lệch nhau → kiểm xung đột **trước** khi ghi, ghi đồ thị trong một giao dịch.

## 6. Bảo vệ app cục bộ

App không có đăng nhập, nên trang web độc hại mở trong cùng trình duyệt, chương trình khác hay người khác dùng chung máy đều là
mối nguy thật.

- **Mã phiên** (`app/core/entry.py`, từ 2026-12-30): mở bằng cửa sổ app thì mỗi lần chạy có một mã riêng. Chỉ cửa sổ
  và server MCP do app mở là vào được, trình duyệt thì không. Nơi khác nhận 401. Không chặn được
  phần mềm độc chạy bằng chính tài khoản Windows của sinh viên: nó đọc thẳng được tệp trong `data/`.
- **CSRF:** trang lạ gửi form tới `127.0.0.1`. Phòng: chỉ nhận JSON, kiểm `Origin` và `Sec-Fetch-Site`, không bật CORS.
- **DNS rebinding:** tên miền của kẻ xấu đổi sang trỏ `127.0.0.1` để đọc dữ liệu. Phòng: `TrustedHostMiddleware` chỉ
  nhận vài tên Host.
- **Lỗi đã gặp:** mở bằng `localhost` thì đăng nhập Google hỏng vì cookie gắn với `127.0.0.1`. Sửa: trả 409 kèm địa chỉ
  đúng thay vì lỗi khó hiểu.

## 7. Bí mật

| Sự cố | Sửa |
|---|---|
| Token bot Telegram bị ghi vào `logs/app.log`: thư viện `httpx` log URL đầy đủ, mà token nằm trong URL. Test không phát hiện vì đã giả lập thư viện | hạ mức log `httpx`, thêm bộ lọc che token, test hỏng trên code cũ |
| Người dùng gõ mật khẩu vào chat | từ chối ngay bằng code, không lưu, không gửi model |
| Khóa API | mã hóa DPAPI, API không bao giờ trả lại; `.env` không lên git |

**Bài học về test:** giả lập (mock) quá nhiều thì test không còn thấy lỗi thật.

## 8. Che thông tin cá nhân (PII)

`app/core/pii.py` che mã sinh viên, số điện thoại, email, địa chỉ, tên người trước khi gửi model. Tiếng Việt làm việc
này khó:

- "anh Hùng" là tên, "Anh Văn" là môn;
- "thay do an" là "thay đồ án", không phải người;
- "phố Bà Triệu", "học bổng Trần Đại Nghĩa" là tên riêng công cộng;
- chính tên sinh viên tự giới thiệu thì **giữ** để trợ lý gọi đúng;
- trong tài liệu của dự án, tên sau học hàm, học vị («TS. …», «GVHD: …») thì **giữ**, để hỏi được ai dạy môn nào
  (`pii.titled_names`); tên trong bảng điểm và sau «thầy», «cô» vẫn che.

Cách làm đúng: viết ca test trước, **gồm cả ca không được che**. Luật dựa vào ngữ cảnh nên luôn còn sót và che thừa; các
giới hạn đó được ghi công khai trong [remaining_work.md](../remaining_work.md).

Hệ quả phụ đã gặp: model chỉ thấy dấu che thay cho địa chỉ email nên để trống người nhận (15/23 lần trượt trong đánh giá
nhiều bước) → công cụ điền lại địa chỉ duy nhất sinh viên đã ghi.

## 9. Prompt injection

Model không phân biệt được "dữ liệu" và "lệnh". Phòng nhiều lớp:

1. prompt nói rõ kết quả tool là dữ liệu;
2. bộ lọc bằng luật quét tin vào, kết quả tool, câu trả lời (`guardrails.py`);
3. **lớp quyết định**: tool không có quyền ghi; mail không phải tool; không có shell;
4. giao diện không vẽ ảnh, không cho bấm link ngoài nguồn (chặn đường tuồn dữ liệu qua URL).

Lớp 1 và 2 có thể bị vượt, lớp 3 mới là chốt chặn thật.

**Còn hở (theo review 2026-12-19; kiểm nhanh ngày 2026-12-23 chưa thấy sửa):**

- nội dung tệp đính kèm và tài liệu dự án chưa qua bộ quét, trong khi tool `memory` ghi không cần duyệt;
- route xác nhận gửi mail và chạy script dùng `require_local_json`, chấp nhận yêu cầu không có `Origin`, nên một chương
  trình khác trên máy có thể tự xác nhận thay người dùng. Đề xuất của review: dùng `require_page_click`.

## 10. Mail: ví dụ thiết kế "không thể lạm dụng"

```
agent  -> chỉ mở thẻ soạn sẵn (không import module gửi mail; có test canh)
người  -> sửa, bấm «Xem trước»     -> server khóa nội dung (digest + nonce)
người  -> bấm «Xác nhận gửi»       -> gửi đúng nội dung đã khóa, một lần
```

Thêm: đúng một người nhận, chỉ điền sẵn khi người dùng tự viết địa chỉ đó, cảnh báo ngoài trường, tối đa 3 thư/10 phút
và 10 thư/ngày, chặn trùng 24 giờ.

## 11. Chạy mã lạ

Skill tải lên dạng ZIP có thể kèm script. Mã đó chỉ chạy qua: kế hoạch → thẻ duyệt → kiểm lại phiên bản và hash → CPython
biên dịch sang WebAssembly, chỉ thấy thư mục của nó ở chế độ chỉ đọc, không mạng, giới hạn bộ nhớ và thời gian. Một lỗi
đã sửa: script đang kẹt trong lời gọi của máy chủ không bị giết được.

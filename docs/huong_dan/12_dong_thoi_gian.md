# 12. Dòng thời gian phát triển và chuyện gặp trên đường

[Về mục lục](00_muc_luc.md)

Rút từ hơn 200 mục của [bk_agent_progress.md](../bk_agent_progress.md). Mỗi giai đoạn kể: làm gì, vướng gì, gỡ ra sao.

## Ngày 11-27: ra đời và nhiều nguồn model

**Làm:** clone từ repo cũ; vỏ desktop; khay hệ thống; hiện từng bước, thẻ duyệt, nút Dừng; nhiều nguồn model. Lịch sử
chat chuyển sang SQLite, không dùng PostgreSQL.

**Chuyện đáng kể: nút «Tải model» đứng 0% hơn 5 phút.**

- Ollama lấy được tệp mô tả model, nhưng phần dữ liệu nằm trên máy chủ Cloudflare R2 mà mạng đang dùng không kết nối
  được. Ollama tự thử lại mãi, không báo lỗi, nên app chờ mãi.
- Sửa: 90 giây không có byte mới thì coi là kẹt và đóng kết nối; model mặc định thì tự tải cùng model từ Hugging Face;
  thanh tiến độ hiện "đang kết nối" thay vì 0%.
- Bài học: **mọi thao tác mạng phải có hạn "không tiến triển"**, không chỉ hạn tổng.

**Đổi ý:** ban đầu chỉ cho nguồn model miễn phí, sau cho tự thêm nhà cung cấp tương thích OpenAI. Số "hạn mức lượt mỗi
ngày" do agent viết code tự điền theo trí nhớ bị gỡ vì chưa đối chiếu nguồn chính thức. Bài học: **đừng để số bịa nằm
trong cấu hình.**

## Ngày 11-30 đến 12-02: giao diện, system prompt, chỉ đường, đo lường

**Làm:** system prompt chung; trả lời nhanh lời chào; chọn model trong chat; skill chỉ đường (dữ liệu OpenStreetMap, vẽ
ảnh bằng Pillow); trace Langfuse; benchmark quy chế.

**Chuyện chỉ đường:**

- Tuyến đến D9 **xuyên qua tường rào**, vì đồ thị đường coi trong và ngoài trường là một. Sửa: thêm ranh giới khuôn
  viên, chỉ cổng nối hai phía. Đường dài hơn (640 m thay vì 520 m) nhưng đi được thật.
- Nhãn đè lên tuyến, cổng mất tên còn trơ chấm đỏ. Sửa: giữ chỗ dọc tuyến; không đặt được nhãn thì bỏ cả chấm.
- Tên cổng đặt tạm theo phố sai; chủ dự án đi xác nhận từng cái và có trang duyệt 57 mốc.

Bài học: **thuật toán đúng trên dữ liệu sai vẫn ra kết quả sai**, và dữ liệu địa phương cần người thật kiểm.

**Model lỗi thì dừng và báo** (12-02): bỏ cơ chế tự chuyển model dự phòng.

## Ngày 12-03: ngày nhiều thay đổi nhất

**Làm:** tổ chức lại cấu trúc theo Hermes Agent; mỗi skill một thư mục; trí nhớ kiểu Hermes; sandbox WebAssembly; vòng
agent làm đường chính (sau cờ); Dừng cắt ngay.

**Chuyện link chết:** trang `ctt.hust.edu.vn` đóng, mọi link cũ trả 404 kể cả PDF. Phải tìm trang thay thế và lập bảng
ánh xạ link. Kho tri thức có link ngoài thì **phải có cách thay hàng loạt**.

**Đo vòng agent lần 1: không đạt** (69,1% so với 93,4%). Ba skill chưa có tool nên agent không có gì để chọn. Thêm tool,
thêm đường tắt sau lần đọc cuối, rút gọn prompt. Lần 2: 89,7% nhưng câu quy chế chậm hơn 49%. Chấm tay các ca lệch,
phân ra lỗi thật và khác biệt chấp nhận được, sửa bốn nhóm lỗi thật:

- câu dài về bản nháp đang chờ không được hiểu → tool hiện lại thẻ; agent **không bao giờ** tự chốt hay hủy;
- hỏi thêm quá nhiều khi đặt lịch → đủ ngày hoặc giờ thì lập nháp;
- chỉ đường ra ngoài trường → tool chỉ nhận đích trong trường;
- không mở được thẻ Skills → thêm tool.

Lần 3 đạt theo tiêu chí đã nới. **Cờ vẫn tắt** cho đến khi chủ dự án quyết.

## Ngày 12-07 đến 12-09: review từng skill, đọc ảnh, cổng đào tạo

**Đọc ảnh, bốn lỗi:**

1. app coi model đọc ảnh là có dù Ollama đang tắt, hỏi đồng ý rồi luôn lỗi;
2. nói ảnh gửi ra "dịch vụ bên ngoài" trong khi model chạy trên máy;
3. Tesseract tách cột mã học phần khỏi dòng của nó → đổi chế độ phân trang `--psm 6`;
4. ngưỡng tin cậy quá thấp: ảnh đọc đúng 4/12 vẫn được 77–80 điểm → nâng ngưỡng theo số đo.

**Regex không dấu:** "cho tôi xem" bị hiểu là "buổi tối"; "phòng k12" bị hiểu là khóa K12; giờ "1.5h" bị hiểu là điểm.
Sửa bằng cách đòi ngữ cảnh ("buổi/ca/thứ" đứng trước) và **thêm ca đo trước khi sửa**.

**Cổng đào tạo:**

- chưa đăng nhập thì trang tự chuyển hướng, thao tác ném lỗi và app báo "chưa đọc được" → phân biệt ba trạng thái (có
  điểm / lỗi trang / cần đăng nhập);
- đọc xong cửa sổ Chrome vẫn mở → đóng hẳn, trừ khi đang chờ đăng nhập hoặc chờ reCAPTCHA;
- Ollama mở cửa sổ chào mỗi lần app khởi động → chạy `ollama serve` ẩn.

**Script lạ vượt hạn:** script gọi `sleep(3600)` trong lời gọi host thì vượt timeout và giữ khóa. Sửa: chạy wasmtime
trong tiến trình con để giết được.

## Ngày 12-11: đợt MCP đầu

Biến năng lực đọc thành tool MCP (18 tool), thêm công tắc «Cho agent ngoài gọi», thêm việc ghi lịch và đăng ký dưới
dạng bản nháp, cho app nhận server MCP bên ngoài.

## Ngày 12-14 đến 12-16: tối ưu và tái cấu trúc

- trace đủ bước, bộ đệm đọc, ghi chú lý do, tối ưu prompt, tự đăng ký học phần trên cổng;
- chia thay đổi chưa commit thành nhiều commit theo chủ đề;
- giảm chi phí mỗi lượt, đọc song song, giảm thời gian khởi động, hiệu năng web, dọn dữ liệu, gỡ mã chết;
- chuyển toàn bộ skill sang server `mcp_servers`, từng bước, có test so sánh;
- sửa link trần dính ngoặc kép thành tên miền rác.

## Ngày 12-17: tracing

Trace từ lượt thứ hai **mất gốc**: FastAPI tự tạo span mà Langfuse không xuất, nên span của lượt trỏ tới cha không tồn
tại. Việc ghi nhớ chạy ở thread riêng thì tạo trace mồ côi. Token còn bị **cộng hai lần** phần cache.

Bài học: công cụ đo cũng có lỗi; hãy kiểm số của nó với số của nhà cung cấp.

## Ngày 12-18: MCP chia nhóm, giao diện, hỏi lại

Chia 7 server con; thêm `ask_user`; chuyển động giao diện có công tắc riêng; duyệt rõ hơn; chuyển qua lại giữa cửa sổ
app và trình duyệt, mang theo cài đặt hiển thị.

## Ngày 12-19: ngày của độ tin cậy

- nén ngữ cảnh, dreaming, guardrails, rút bài học từ lần bị sửa;
- thử lại khi model lỗi; trả lời được khi chạm trần;
- phát hiện và xử lý GraphRAG hỏng;
- bỏ Telegram;
- địa chỉ `bk-agent.localhost`;
- skill kế hoạch ôn thi **chỉ bằng chữ**, dùng tool có sẵn. Đây là dấu hiệu kiến trúc đã ổn: thêm năng lực không cần
  viết mã.

## Ngày 12-20 đến 12-22: đo đạc và báo cáo

- **Giữ phạm vi áp dụng:** model nhìn thấy dòng "Áp dụng" nhưng vẫn viết như quy định chung. Thêm ghi chú bằng code và
  một quy tắc; đọc tay 10 câu lỗi thì 7 câu hết, vài câu còn thiếu. Ghi đúng cả phần chưa được.
- **Đổi giám khảo:** giám khảo model rẻ chấm dễ hơn hẳn trên cùng câu trả lời, không thay được.
- So bốn model nhúng; chạy lại benchmark truy hồi; đánh giá việc nhiều bước; chấm tay 294 câu.
- Đánh giá nhiều bước phát hiện hai lỗi app (người nhận thư để trống, không sửa được lịch theo tên) và một lỗi của
  chính bộ đo.
- Chấm tay: sau khi xem lại 6 câu (lúc này đã biết điểm của giám khảo model, **không còn mù**), số đúng đủ là app 83,
  GraphRAG 83; chủ dự án quyết định **giữ điểm gốc** (app 84, GraphRAG 85). Ghi cả hai là cách báo cáo trung thực.

## Những nhịp làm việc lặp lại

| Thói quen | Ví dụ |
|---|---|
| Kế hoạch trước, chia bước nhỏ | agent 5a–5h, MCP 4a–4h |
| Cờ tắt cho thay đổi lớn | cờ của vòng agent lúc mới bật (đã gỡ cùng chuỗi cũ) |
| Đặt tiêu chí trước khi đo | ba lần đo vòng agent |
| Xin phép trước khi tốn tiền | mọi eval trả phí ghi "chủ dự án duyệt" |
| Ghi số test sau mỗi bước | từ 1.739 lên 3.689 |
| Ghi cả điều chưa làm | "chưa thử với model thật", "chưa đo lại" |

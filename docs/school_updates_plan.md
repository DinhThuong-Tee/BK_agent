# Kế hoạch: sinh viên tự lấy văn bản mới của trường

Trạng thái: **đã làm** (2026-12-30, chủ dự án: «làm tất cả đi»). Chưa thử tay trong cửa sổ app và chưa có trong bản cài nào.

Khác với đề xuất bên dưới:
- Kho riêng tìm bằng BM25 (dùng thống kê từ của kho chính) và E5 cục bộ (2026-12-31). Chỉ mục vector ở
  `HOME/data/user_corpus/vectors.npz`. Một đoạn được ghép khi qua ngưỡng BM25, hoặc cosine không kém đoạn chính thức
  tốt nhất quá 0,005 và từ 0,87 trở lên. Ngưỡng BM25 còn đòi đoạn phủ 0,6 trọng số IDF của các từ trong câu hỏi.
- OCR đã làm (đề xuất ban đầu là để sau). Bộ cài không kèm Tesseract, nên trên máy bản cài bản quét chỉ đọc được khi máy
  có Tesseract tiếng Việt, sinh viên đã bấm «Tải công cụ đọc ảnh» (khoảng 20 MB, `docs/release.md`) hoặc đã thêm model OCR.
- Nguồn liệt kê: sổ tay CTSV (API `GetWebTitleLst`) và RSS `sinh-vien`, `dao-tao`, `tuyen-sinh` của `hust.edu.vn`. Trang các
  trường, khoa mở bằng cách dán địa chỉ.
- Không giữ tệp gốc tải về, chỉ giữ chữ đã tách và link.
- Hỏi một mã số sinh viên có trong danh sách không (2026-12-31, `lookup.py`): app tự tìm đúng từng chữ số trong kho riêng và ghi dòng tìm được
  lên đầu câu trả lời. Model không thấy mã số (`pii.py` che trước) và chỉ được báo là app đã tra. Không thấy thì app không kết luận là không có tên.
- Thêm một bài là đọc luôn mọi tệp đính kèm PDF, Word, Excel, PowerPoint của bài (2026-12-31; `files.py` nhận dạng theo nội dung tệp, bảng giữ thành hàng): «Thêm», «Thêm bài mới», «Thêm tất cả» gửi `/add` không kèm danh sách
  tệp; ở bản xem trước các tệp được tích sẵn, bỏ tích tệp nào thì lần sau tệp đó vẫn để trống (`left_out` trong `meta.json`). Tệp không đọc được thì
  bỏ qua và ghi tên, lý do vào `unread`, xem khi mở bài trong «Trong kho của tôi»; riêng tệp mà bản cũ trong kho đang có thì giữ nguyên bản cũ.
  Bài thêm từ trước (`reader` trong `meta.json` cũ hơn `store.READER`) đọc lại bằng nút «Đọc tệp đính kèm»; đổi loại tệp đọc được thì tăng số đó.
  Gặp lỗi 429 thì chờ rồi đọc tiếp từ tệp đang dở. Tiêu đề mỗi đoạn của tệp có tên tệp, để «Điều 3» của nghị định không lẫn với «Điều 3» của bài.

## Mục tiêu

Trong khoảng giữa hai bản phát hành, sinh viên xem được văn bản, thông báo mới của trường, chọn văn bản cần lấy và thêm vào
kho tra cứu trên máy mình. Bản phát hành sau, chủ dự án vẫn lọc, đối chiếu và dựng lại như hiện nay.

## Đánh giá

Nên làm. Phần lớn làm được mà không tốn phí API: tải trang, tách chữ và tính vector E5 đều chạy trên máy.

| Rủi ro | Cách xử lý |
|---|---|
| Văn bản chưa đối chiếu, bảng hoặc số bị tách sai | Ghi rõ «Bạn tự thêm, chưa đối chiếu» ở nguồn và trong câu trả lời, luôn kèm link bản gốc |
| Văn bản mới mâu thuẫn hoặc thay thế văn bản trong kho | Câu trả lời nêu cả hai kèm ngày, không tự chọn một bên |
| Thêm đoạn làm lệch kết quả tra cứu đang đúng | Kho riêng, không trộn vào thống kê BM25 của kho chính |
| Nội dung tải về chứa chỉ dẫn độc hại | Chỉ tải từ nguồn cho phép, qua `guardrails`, coi là dữ liệu |
| PDF scan không có lớp chữ | Bản đầu không thêm vào kho, chỉ cho mở bản gốc |
| Trang của trường đổi cấu trúc | Báo «không đọc được trang X», các nguồn khác và kho chính vẫn chạy |

## Thiết kế

### Lưu trữ

`HOME/user_corpus/<id>/`: `meta.json` (url, tiêu đề, ngày đăng, ngày lấy, sha), bản gốc, và các tệp `.md` đã tách đoạn.
Chỉ mục vector riêng ở `HOME/user_corpus/index.npz`. Không ghi vào `CORPUS` hay `input/`.

### Tra cứu

- Một bộ truy hồi thứ hai trên kho riêng. Kết quả kho chính giữ nguyên, thêm tối đa 2 đoạn từ kho riêng khi đủ liên quan.
- Chưa tải model E5 thì kho riêng dùng BM25.
- GraphRAG không đánh chỉ mục kho riêng (tốn phí). Câu đi đường `local`/`global` vẫn nhận thêm các đoạn này.

### Nguồn

| Nguồn | Tình trạng kiểm tra ngày 2026-12-30 |
|---|---|
| `hust.edu.vn` | Có `sitemap.xml` chia theo mục, kèm ngày sửa (`news`, `sinh-vien`). Mục `van-ban` rỗng. Có RSS tin tức |
| `ctsv.hust.edu.vn` | Trang dựng bằng JavaScript. Đã có API đọc từng bài theo ID; **chưa tìm thấy API liệt kê bài** |
| Trang các trường, khoa; `e.hust.edu.vn` | Chưa khảo sát. Để giai đoạn sau |

Tệp trên Google Drive hoặc SharePoint chỉ tải khi một trang `*.hust.edu.vn` dẫn thẳng tới nó (đúng quy tắc dữ liệu hiện tại).

### Giao diện

Một trang «Văn bản mới»: danh sách (tiêu đề, nguồn, ngày), xem trước, nút «Thêm vào kho của tôi», danh sách đã thêm kèm
nút xóa. Sinh viên tự bấm; không có tool agent nào tự thêm.

### Khi có bản phát hành mới

So URL (kể cả `url_moved`) với `meta.json` của kho mới. Văn bản đã có trong kho chính thức thì gỡ bản tự thêm và báo cho
sinh viên. Văn bản chủ dự án không chọn thì vẫn giữ, sinh viên tự xóa.

## Lộ trình

| Bước | Việc | Xong khi |
|---|---|---|
| 1 | Khảo sát nguồn: API liệt kê của CTSV, cách tách ngày và tệp đính kèm trên `hust.edu.vn` | Lấy được danh sách bài mới của hai nguồn bằng script |
| 2 | Tải và tách một văn bản (HTML, PDF có lớp chữ) thành đoạn `.md`; chặn tên miền, dung lượng, chuyển hướng lạ | Test với trang lưu sẵn, không cần mạng |
| 3 | Kho riêng, chỉ mục riêng, ghép vào truy hồi, gắn nhãn nguồn | 82 câu eval cho kết quả truy hồi như cũ khi kho riêng rỗng; khi kho riêng có văn bản, đoạn của kho chính không đổi |
| 4 | API và trang «Văn bản mới» | Thêm, xem nguồn, xóa được trong app |
| 5 | Kiểm tra định kỳ mỗi ngày (tắt được), gỡ trùng khi có bản phát hành mới | Test cho cả hai |
| 6 | Sao lưu, xuất và xóa dữ liệu gồm cả kho riêng; cập nhật `docs/data_retention.md` | Test trang «Dữ liệu» |

Chức năng này đổi code app, nên máy sinh viên chỉ có nó từ bản phát hành app kế tiếp.

## Cần chủ dự án quyết

| Câu hỏi | Đề xuất |
|---|---|
| Lấy cả thông báo (học bổng, lịch thi…) hay chỉ quy chế, quy định? | Cả hai, lọc theo loại. Thông báo mới là thứ hay ra giữa hai bản phát hành |
| App tự kiểm tra hay chỉ khi bấm? | Tự kiểm tra danh sách mỗi ngày; thêm vào kho thì luôn do sinh viên bấm |
| Cho sinh viên dán link bất kỳ của `*.hust.edu.vn`? | Có. Đây là cách dự phòng khi danh sách tự động bỏ sót |
| OCR cho bản scan? | Để sau, vì dễ sai số |

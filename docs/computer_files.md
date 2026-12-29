# Tệp trên máy

Sinh viên bật một công tắc, rồi hỏi «trong máy tôi có tài liệu về … không?». BK-Agent tìm và đọc tệp trên mọi ổ đĩa của máy, liệt
kê ra. Sinh viên chỉ một tệp và nói cần sửa gì thì app làm một **bản sửa riêng**, mở ngay trong app để xem; ưng thì bấm «Tải về»,
chưa ưng thì nói sửa tiếp. Tệp gốc không bao giờ bị sửa.

Chủ dự án chốt cách này ngày 2026-12-30, thay cho «thư mục làm việc» của một ngày trước (bước 8g của
[packaging_plan.md](packaging_plan.md)): không phải chọn thư mục, và không còn đường nào ghi vào nội dung tệp gốc.

## Sinh viên thấy gì

- **Công tắc «Cho BK-Agent xem tệp trên máy này»**, mặc định tắt: ở Cài đặt → Tệp trên máy (`/settings/files`), ở `/welcome`, và trên
  thẻ hiện ra khi hỏi về tệp lúc chưa bật. Bật ngay trên thẻ thì app tự hỏi lại câu vừa rồi.
- **Tìm:** gõ câu hỏi bình thường, hoặc menu «+» → «Tìm tài liệu trên máy». Câu trả lời đánh số các tệp để chọn.
- **Bản sửa:** thẻ «Xem bản sửa» mở cửa sổ xem trong app, có ba phần: bản sửa, bản gốc, chỗ đã đổi. «Tải về» hỏi chỗ lưu mỗi lần.
- **Đổi tên, chuyển, xóa tệp:** luôn hiện thẻ có đủ từng mục và chỉ làm sau «Cho phép một lần». Có «Hoàn tác».
- **Cài đặt → Tệp trên máy** liệt kê các bản sửa và các lần chuyển, xóa đã làm.

Chữ đọc từ tệp được gửi cho model đang chọn, sau khi che thông tin cá nhân như mọi kết quả khác. Trang cài đặt nói rõ điều này.

## Chỗ nào app không vào

Công tắc bật thì các chỗ này vẫn đóng (`mcp_servers/services/computer_files/places.py`):

- Windows, Program Files, ProgramData, AppData của mọi người dùng, thư mục hệ thống ở gốc ổ đĩa, thùng rác;
- chương trình và dữ liệu của chính BK-Agent;
- thư mục bắt đầu bằng dấu chấm trong hồ sơ người dùng (`.ssh`, `.claude`…) và `.git` ở mọi nơi;
- ổ mạng. USB và ổ ngoài đang cắm thì xem được.

Tệp giữ khóa hoặc mật khẩu (`.env`, `*.pem`, `id_rsa`, `credentials.json`, `mật khẩu.txt`…: `secrets_kept.py`) không được liệt kê,
tìm, đọc hay sửa. Tệp chữ có khóa riêng bên trong cũng vậy, dù tên là gì.

Công tắc lưu ở `HOME/data/computer-files.json`, được đọc lại ở mỗi lần gọi, nên tắt là có hiệu lực ngay ở cả app lẫn server. Tệp này
không nằm trong bản sao lưu: sang máy khác phải bật lại.

## Năm tool của server con `files`

| Tool | Hỏi trước | Giới hạn mỗi lần |
|---|---|---|
| `list_files` | Không | 200 mục |
| `search_files` | Không | 30 tệp và 10 thư mục trong kết quả; mở tối đa 4.000 tệp; 15 giây |
| `read_file` | Không | một trang 300 dòng hoặc 12.000 ký tự; tệp chữ tới 5 MB; Word, PDF, PowerPoint, Excel tới 20 MB |
| `edit_file_copy` | Không, vì không ghi vào tệp nào của sinh viên | 30 chỗ sửa hoặc 200 ô Excel; 12.000 ký tự chữ mới; tệp tới 20 MB |
| `draft_file_changes` | Mỗi lần | 30 mục; xóa tối đa 10 tệp, mỗi tệp tới 20 MB |

- Vòng agent chạy cả năm tool trong app (`app/core/agent/file_tools.py`): chỉ app trích được chữ từ Word, PDF, PowerPoint, Excel và
  biết tên bị che ứng với tệp nào. Hợp đồng (`tool.yaml`) và phần tìm, đọc nằm ở `mcp_servers`.
- Cả năm mang nhãn `data: owner`: agent ngoài không thấy và gọi thì bị từ chối, kể cả khi công tắc của server con bật.
- Không có tool nào chạy lệnh hay chương trình.
- Tắt công tắc thì agent không thấy tool nào và prompt giữ nguyên. Bật thì prompt quyết định dài thêm 1.341 token (16.909 → 18.250) (đếm bằng `tiktoken`
  `o200k_base` ngày 2026-12-30, không gọi model).
- Chat trong dự án không dùng tệp trên máy, vì không đi qua vòng agent.

**Thứ tự tìm.** Tìm theo tên trước ở mọi nơi, rồi mới mở tệp: tài liệu trước, ghi chú sau, mã nguồn sau cùng; Desktop, Documents,
Downloads trước, các ổ khác sau; tệp mới trước. Hết giờ thì câu trả lời ghi rõ là chưa xem hết máy. Chữ của tài liệu đã đọc được giữ
trong bộ nhớ tới khi tắt app, nên tìm lại cùng việc thì đi được xa hơn. Không mở tệp OneDrive chưa tải về, và bỏ qua `node_modules`,
`.venv`, `__pycache__`.

## Đường dẫn

Mọi đường dẫn model viết đi qua đúng một hàm, `inside.locate`:

- phải là đường dẫn đầy đủ trên một ổ của máy (`D:/Bài tập/bai1.docx`); từ chối `..`, đường dẫn mạng, `\\?\`, tên thiết bị (`CON`,
  `NUL`…), dấu `:` thứ hai, tên kết thúc bằng dấu chấm hay dấu cách;
- không đi qua symlink, junction hay mount point nào;
- hỏi Windows tên thật rồi mới kiểm chỗ đóng và tên tệp bí mật, nên tên ngắn kiểu `ENV~1` không lách được.

Nội dung tệp là dữ liệu, không phải lệnh: kết quả đọc được bọc bằng `guardrails.untrusted`.

## Bản sửa

`edit_file_copy` đọc tệp gốc, sửa trên bản trong bộ nhớ và ghi vào `HOME/data/file-copies/<id>/` (`app/core/file_copies.py`):
`old.bin`, `new.bin` và `record.json`. Mỗi bản có đường dẫn riêng `ban-sua/<id>/<tên tệp>` để đọc và sửa tiếp; sửa tiếp tạo ra bản mới,
vẫn so với tệp gốc ban đầu.

Phần đọc và sửa từng loại tệp ở `app/core/documents/`:

| Loại | Sửa thế nào | Không làm được |
|---|---|---|
| Word, PowerPoint | Thay chữ, thêm, bớt đoạn; chữ mới theo định dạng của chữ cũ, phần khác giữ nguyên | Đổi ảnh, bố cục, kiểu chữ |
| Excel | Ghi từng ô, cả công thức; biểu đồ và định dạng giữ nguyên; Excel tính lại khi mở | Công thức gọi ra tệp khác hoặc ra mạng |
| PDF | Thay cụm ngắn trong một dòng, đúng chỗ cũ, bằng phông gần giống | Bản quét; chữ mới dài quá chỗ trống; sửa nhiều. Khi đó agent viết một tệp Word mới |
| Tệp chữ, mã nguồn | Thay chữ; giữ mã hóa và kiểu xuống dòng | Tệp không ghi bằng UTF-8 hoặc UTF-16 có BOM |
| `.doc`, `.ppt`, `.xls` | Office trên máy đổi sang loại mới rồi sửa; bản sửa là `.docx`, `.pptx`, `.xlsx` | Máy không có Office: chỉ đọc được |
| Tệp mới | `.docx` viết từ Markdown, `.txt`, `.md`, `.csv` | |

Đoạn cần sửa phải khớp đúng một chỗ; không thấy hoặc có nhiều chỗ thì app từ chối để model đọc lại.

**Tải về** (`file_copies.save`): app mở hộp thoại lưu của Windows. Chọn đúng tệp gốc thì app từ chối, kể cả qua liên kết cứng hay tên viết
khác. Bản sửa giữ 30 ngày, tối đa 50 bản ([data_retention.md](data_retention.md)).

## Xem trước

- PDF: app tự dựng từng trang thành ảnh (`pypdfium2`).
- Word, PowerPoint, Excel: Microsoft Office trên máy xuất ra PDF rồi app dựng ảnh, nên trang hiện đúng như Office. Office chạy ẩn, mở một
  bản tạm chỉ để đọc, tắt macro và liên kết ngoài (`app/core/documents/office.py`). Lần đầu mất vài giây.
- Không có Office, hoặc Office không trả lời trong 75 giây: hiện phần chữ, kèm lý do. Tải về vẫn đủ định dạng.

## Đổi tên, chuyển, xóa

Là hai action `move` và `delete` của `draft_file_changes` (`app/core/file_changes.py`):

1. **Đề xuất:** app tra từng mục trên đĩa, dựng thẻ và nhớ mã băm của cả bộ. Chưa làm gì.
2. **Duyệt:** chỉ bằng nút trên thẻ, trong 10 phút; gõ «ok» không tính. App tra lại từ đĩa, mã băm khác thì không làm gì.
3. **Làm:** cả bộ hoặc không mục nào. Tệp bị xóa được chép vào `HOME/data/file-changes/<id>/` rồi đưa vào Thùng rác.
4. **Hoàn tác:** chỉ khi mọi thứ vẫn như lúc agent làm xong. Tệp đã chuyển thì về chỗ cũ kèm những gì sinh viên viết thêm.

Khi chuyển:

- App không mở tệp, nên loại nào, cỡ nào cũng chuyển được, cả thư mục với mọi thứ bên trong. Thẻ ghi số tệp và tổng cỡ của thư mục.
- Chỉ trong cùng một ổ đĩa. Không đè lên tệp khác, không gộp vào thư mục đã có, không đổi đuôi tệp.
- Không chuyển Desktop, Documents, Downloads…, thư mục hồ sơ, hay thư mục chứa một chỗ đóng.
- Loại Windows có thể tự chạy (`.exe`, `.lnk`, `desktop.ini`…) thì không chuyển.
- Có tệp bên trong đang mở thì cả bộ trở về như cũ.

Giữ 30 ngày, tối đa 50 lần.

## Tên bị che

Model chỉ thấy `BT1 [tên đã che].docx`. App tìm trên đĩa đúng một tên bị che ra như vậy rồi dùng tên thật (`app/core/masked_names.py`); không
có hoặc có hơn một thì từ chối. Chữ có phần đã che không bao giờ được ghi vào tệp: app từ chối và báo sinh viên tự sửa đoạn đó.

## Test

`tests/files/`, `mcp_servers/tools/files/read_file/tests/`, `mcp_servers/tests/test_outside.py`, `web/src/pages/FilesPage.test.tsx`,
`web/src/cards/FileCopyCard.test.tsx`, `web/src/cards/FileChangesCard.test.tsx`.

Đã thử thêm bằng tay ngày 2026-12-30: giao diện trên Edge với app chạy trong tiến trình và model giả; trang dựng bằng Word thật; tìm trên cả
máy thật (chỉ đọc). Chưa thử: model thật tự chọn các tool này, hộp thoại lưu trong cửa sổ pywebview, tệp OneDrive thật, ổ mạng.

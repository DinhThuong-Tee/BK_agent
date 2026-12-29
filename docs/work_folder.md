# Thư mục làm việc

Sinh viên chọn một thư mục trên máy; BK-Agent xem, tìm và đọc tệp trong đó, đề xuất sửa, tạo, xóa tệp chữ, và đổi tên hay
chuyển mọi loại tệp và thư mục con. App chỉ ghi sau khi sinh viên xem đủ thay đổi và bấm «Cho phép một lần», mỗi lần một thẻ, và hoàn tác được. Không có tool chạy
lệnh hay chương trình. Đây là bước 8g của [packaging_plan.md](packaging_plan.md) (P6, C5).

## Sinh viên thấy gì

- **Chọn thư mục:** bằng hộp thoại chọn thư mục của Windows, mở từ Cài đặt → Thư mục (`/settings/folder`), từ menu «+»
  ở ô soạn, hoặc ở `/welcome`. Mở app trong trình duyệt thì nút đó mở hộp thoại trong cửa sổ BK-Agent đang chạy trên
  cùng máy; không có cửa sổ (chỉ chạy server) thì báo là chưa chọn được. Không có ô gõ đường dẫn, và agent không chọn
  hay đổi thư mục được.
- **Một thư mục cho cả app.** Tên thư mục hiện ở ô soạn. Đổi hoặc bỏ được ở Cài đặt → Thư mục; bỏ thì không tệp nào bị
  đụng tới.
- **Thẻ thay đổi:** từng tệp, từng dòng thêm và bớt; tệp đổi tên hay chuyển thì hiện chỗ cũ → chỗ mới. Duyệt là duyệt cả bộ (C5): mọi tệp được ghi, hoặc không tệp nào.
  Thẻ hết hạn sau 10 phút; gõ «ok» không tính là duyệt.
- **Hoàn tác:** nút trên câu trả lời sau khi ghi và trong danh sách thay đổi ở Cài đặt → Thư mục.

## Bốn tool của server con `files`

| Tool | Hỏi trước | Giới hạn |
|---|---|---|
| `list_files` | Không | 200 mục mỗi lần |
| `search_files` | Không | 50 kết quả, 2.000 tệp, 10 giây; không tìm trong Word, PDF, PowerPoint, Excel, tệp hơn 1 MB, thư mục như `node_modules`, `.venv` |
| `read_file` | Không | 300 dòng hoặc 12.000 ký tự mỗi trang; tệp chữ tới 5 MB; Word, PDF, PowerPoint, Excel tới 20 MB |
| `draft_file_changes` | Mỗi lần | 10 tệp sửa, tạo, xóa và 8.000 ký tự chữ mới mỗi bộ; chuyển thì tới 30 tệp hay thư mục, cỡ nào cũng được; sửa tệp tới 512 KB; xóa tệp tới 20 MB |

- Ba tool đọc chạy trên server MCP 8001 (`mcp_servers/services/work_folder/`). Word, PDF, PowerPoint và Excel do app
  trích chữ (`Skill.document_text`), vì code đó thuộc skill `document_reader`.
- `draft_file_changes` chạy trong app (`app/core/agent/file_tools.py`, `app/core/file_changes.py`; dòng thêm và bớt trên thẻ: `app/core/changed_lines.py`), theo đường duyệt có sẵn
  của thẻ `mcp_call`.
- Cả bốn mang nhãn `data: owner`: agent ngoài không thấy và gọi thì bị từ chối, kể cả khi công tắc của server con bật.
- Tool chỉ có trong danh mục của agent khi đã chọn thư mục. Chưa chọn thì prompt giữ nguyên từng byte. Đã chọn thì prompt
  quyết định dài thêm 865 token (16.909 → 17.774, đếm bằng `tiktoken` `o200k_base` ngày 2026-12-30, không gọi model; trước khi
  có `move` là 759).
- Chat trong dự án không dùng thư mục, vì không đi qua vòng agent.

## Thư mục nào không chọn được

`folder.py` từ chối và nêu lý do: gốc ổ đĩa; thư mục hồ sơ người dùng (thư mục con như một môn học trong Documents thì
được); Windows, Program Files, ProgramData, AppData, thư mục của app và dữ liệu của app, cùng mọi thư mục nằm trong hay
chứa chúng; thư mục giữ khóa (`.ssh`, `.git`…); thư mục trên mạng.

Lựa chọn lưu ở `HOME/data/work-folder.json`, được đọc và kiểm lại ở mỗi lần gọi, nên bỏ hay đổi thư mục có hiệu lực ngay ở
cả app lẫn server.

## Giữ trong thư mục

Mọi đường dẫn model viết đi qua đúng một hàm, `inside.locate`:

- chỉ nhận đường dẫn tương đối; từ chối `..`, đường dẫn tuyệt đối, UNC, `\\?\`, tên thiết bị (`CON`, `NUL`, `COM1`…),
  dấu `:` (luồng dữ liệu phụ), tên kết thúc bằng dấu chấm hay dấu cách;
- không đi qua symlink, junction hay mount point nào, kể cả liên kết trỏ vào trong thư mục;
- hỏi Windows tên thật rồi mới kiểm lại vị trí và tên tệp bí mật, nên tên ngắn kiểu `ENV~1` không lách được.

Tệp giữ khóa hoặc mật khẩu (`.env`, `*.pem`, `id_rsa`, `credentials.json`, `mật khẩu.txt`…: `secrets_kept.py`) không được liệt
kê, tìm, đọc hay sửa. Tệp chữ có khóa riêng bên trong cũng vậy, dù tên là gì.

Nội dung tệp là dữ liệu, không phải lệnh: kết quả đọc được bọc bằng `guardrails.untrusted`, và thông tin cá nhân bị che trước
khi gửi model như mọi kết quả khác. App chưa đọc tệp hướng dẫn kiểu `CLAUDE.md` trong thư mục làm chỉ dẫn.

## Ghi và hoàn tác

1. **Đề xuất:** app tính nội dung trước và sau của từng tệp, dựng thẻ và nhớ mã băm của cả bộ. Chưa ghi gì.
2. **Duyệt:** app tính lại từ đĩa. Mã băm khác (tệp đã đổi, thư mục đã đổi) thì không ghi gì và báo đọc lại.
3. **Ghi:** chép bản cũ vào `HOME/data/file-changes/<id>/`, ghi tệp tạm cạnh chỗ đích rồi đổi tên. Một tệp hỏng (đang mở,
   chỉ cho đọc) thì các tệp đã ghi được trả lại. Tệp nào không trả lại được thì app nêu tên và giữ bản cũ để hoàn tác sau.
4. **Xóa:** đưa vào Thùng rác của Windows; ổ không có Thùng rác thì xóa hẳn, bản cũ vẫn ở `file-changes`.
5. **Hoàn tác:** chỉ khi mọi tệp vẫn đúng như lúc agent ghi xong. Sinh viên đã sửa tiếp thì app không ghi đè.

## Đổi tên, chuyển tệp và thư mục

Là action `move` của `draft_file_changes`, với `path` là chỗ cũ và `to` là đường dẫn mới đủ cả tên. Đi cùng thẻ, cùng nút duyệt và
cùng cách ghi ở trên; khác ở các điểm sau:

- App không mở tệp, nên chuyển được cả Word, PDF, ảnh và tệp OneDrive chưa tải về. Thư mục đích chưa có thì app tạo; thư mục cũ
  trống thì để nguyên.
- Không bao giờ chuyển đè lên tệp khác. Đổi mỗi chữ hoa, chữ thường của tên thì được.
- Đuôi tệp phải giữ nguyên, để một tệp không lặng lẽ thành loại khác (`.txt` thành `.bat`). Loại Windows có thể tự chạy thì không
  chuyển.
- Mỗi tệp chỉ có một thay đổi trong một bộ: vừa chuyển vừa sửa một tệp, hoặc đổi chỗ hai tệp cho nhau, thì phải chia nhiều lần.
- **Tên bị che:** model chỉ thấy `BT1 [tên đã che].docx`. App tìm tệp có tên bị che ra đúng như vậy và hiện tên thật trên thẻ; không có
  hoặc có hơn một tệp như vậy thì từ chối. Tên mới chỉ dùng lại được phần che khi chép nguyên cả tên cũ. `read_file` chưa hiểu tên bị che.
- **Hoàn tác** đưa tệp về chỗ cũ kèm những gì sinh viên đã viết thêm từ đó. Chỗ cũ đã có tệp khác, hoặc tệp đã chuyển không còn, thì
  cả bộ không hoàn tác. Nhiều lần thay đổi dính tới cùng một tệp thì hoàn tác lần mới nhất trước.

Với cả thư mục:

- Thư mục đi cùng mọi thứ bên trong, kể cả tệp ẩn, tệp giữ khóa và liên kết; app không mở tệp nào. Thẻ ghi số tệp và tổng cỡ (đếm
  tối đa 2 giây, chưa hết thì ghi «hơn»).
- Không gộp vào thư mục đã có, không chuyển vào chính nó. Không chuyển được thư mục đang chọn làm thư mục làm việc.
- Tệp thêm hay sửa trong thư mục sau khi thẻ hiện ra vẫn đi cùng. Thư mục bị thay bằng một thư mục khác cùng tên thì app không chuyển.
- Có tệp bên trong đang mở thì Windows không cho chuyển; app chờ 2 giây rồi trả mọi thứ về như cũ và báo.
- Không chung một bộ với thay đổi khác nằm trong thư mục đó, ở chỗ cũ hay chỗ mới: chia thành hai lần.

Bản cũ giữ 30 ngày và tối đa 50 bộ ([data_retention.md](data_retention.md)).

App từ chối đề xuất khi:

- đoạn cần sửa có phần đã che («… đã che»), để chữ thay thế không lọt vào tệp thật;
- tệp không ghi bằng UTF-8 hoặc UTF-16 có BOM: vẫn đọc được, nhưng app không sửa để khỏi hỏng dấu;
- tệp không phải tệp chữ (Word, Excel, ảnh…), hoặc là loại Windows có thể tự chạy (`.exe`, `.lnk`, `.url`, `desktop.ini`…);
- đoạn cần thay không có, hoặc có ở nhiều chỗ trong tệp.

Tệp `.csv` mới có BOM để Excel đọc đúng tiếng Việt. Tệp cũ giữ nguyên mã hóa và kiểu xuống dòng. Tệp OneDrive chưa tải về
máy thì không được mở khi tìm, để app không tự tải cả thư mục.

## Test

`tests/files/` (thư mục, đường dẫn, đọc, ghi, chuyển và hoàn tác, vòng agent, route), `mcp_servers/tools/files/read_file/tests/`,
`mcp_servers/tests/test_outside.py`, `web/src/pages/WorkFolderPage.test.tsx`, `web/src/cards/FileChangesCard.test.tsx`.

Chưa thử thật: hộp thoại chọn thư mục trong cửa sổ pywebview, thư mục OneDrive thật (test giả lập cờ tệp), ổ mạng, và model
thật tự gọi các tool này.

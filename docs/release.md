# Dựng và phát hành bản đóng gói

Dành cho chủ dự án, người dựng và đăng bản cài. Lý do của từng lựa chọn nằm ở [packaging_plan.md](packaging_plan.md).

## 1. Thư mục riêng, không bao giờ vào git

`%USERPROFILE%\.bk-agent\release\` giữ những thứ bản dựng cần mà repo không được chứa. Nên có một bản sao ở nơi khác (USB, kho mật khẩu).

| Tệp | Để làm gì | Ai tạo |
|---|---|---|
| `forbidden.txt` | Mỗi dòng một chuỗi không được lọt vào bản phát hành: email, mã số sinh viên, tên tài khoản Windows. Thấy chuỗi nào thì bản dựng dừng | đã tạo ngày 2026-12-29, chủ dự án xem lại và thêm bớt |
| `google-client.json` | Client Google dùng chung cho mọi sinh viên (mục 2) | chủ dự án |
| `signing-key.bin` | Khóa ký chính (mục 6). Windows mã hóa cho đúng tài khoản này trên đúng máy này, nên chép sang nơi khác cũng không dùng được | `publish.py keys` |
| `signing-key-spare.txt` | Khóa ký dự phòng, chữ thường: ai đọc được là ký được. Chép sang nơi khác rồi xóa khỏi máy này | `publish.py keys` |

## 2. Tạo client Google dùng chung

Làm một lần, khoảng 10 phút, bằng tài khoản Google của chủ dự án. Thiếu tệp này thì bản dựng vẫn chạy, nhưng mỗi sinh viên phải tự tạo client
mới nối được Google Calendar.

1. Mở [Google Cloud Console](https://console.cloud.google.com/), tạo một project mới, ví dụ `bk-agent`. Dùng project riêng: giới hạn 100
   người dùng ở bước 5 tính cho cả đời project và không đặt lại được.
2. Tìm **Google Calendar API** trong ô tìm kiếm, bấm **Enable**.
3. Vào **Google Auth platform → Branding → Get started**:
   - App name: `BK-Agent`. Tên này hiện trên màn hình xin quyền; đừng dùng tên hay logo của Trường.
   - User support email và Contact information: email muốn công khai cho người dùng.
   - Audience: chọn **External**. Đừng chọn **Personal**: loại đó chỉ cho đúng tài khoản tạo project đăng nhập, và không đổi lại được.
4. Vào **Data Access → Add or remove scopes**, dán vào ô nhập tay rồi lưu: `https://www.googleapis.com/auth/calendar.events.owned`.
   Đây là quyền duy nhất app xin. Ghi lại Google xếp nó vào nhóm nào (non-sensitive, sensitive hay restricted), vì tài liệu không nói; nhóm này
   quyết định có phải xác minh app hay không. Ngày 2026-12-30 Google xếp quyền này vào nhóm **sensitive**: phải xác minh trước khi mở rộng.
5. Điền địa chỉ trang chủ và trang chính sách riêng tư ở **Branding** trước; thiếu hai địa chỉ này thì nút Publish bị khóa. Tên miền
   của hai trang cũng phải có trong **Authorized domains**. Rồi vào **Audience**, bấm **Publish app** để chuyển sang **In production**. Để ở **Testing** thì phải thêm email của từng sinh viên, và mỗi lần
   đăng nhập hết hạn sau 7 ngày. Khi chưa xác minh, sinh viên thấy cảnh báo «Google hasn't verified this app» (bấm **Advanced → Go to
   BK-Agent**), và tối đa 100 người mới được dùng.
6. Vào **Clients → Create client**:
   - Application type: **Desktop app**.
   - Tích **Use this client for an AI-powered agent**: BK-Agent đúng là agent làm việc thay người dùng, và mục này không đổi được sau khi tạo.
   - Bấm **Create**, rồi **Download JSON** ngay trong hộp hiện ra. Google chỉ cho xem client secret một lần này.
7. Đổi tên tệp vừa tải thành `google-client.json`, chép vào `%USERPROFILE%\.bk-agent\release\`, rồi dựng lại (mục 3).

Đã làm xong cả bảy bước ngày 2026-12-30: project `bk-agent-519219` đang ở **In production**, chưa xác minh.

Hai trang nằm ở <https://dinhthuong-tee.github.io/BK_agent/> và <https://dinhthuong-tee.github.io/BK_agent/privacy.html>, đăng bằng GitHub Pages từ nhánh
`gh-pages`; nhánh đó chỉ chứa nội dung của `scripts/release/site/`. Sửa trang thì sửa ở thư mục này, commit, rồi đẩy lại (chủ dự án duyệt từng lần đẩy):

```powershell
git fetch github gh-pages
$c = git commit-tree HEAD:scripts/release/site -p github/gh-pages -m "Cập nhật trang"
git push github "${c}:refs/heads/gh-pages"
```

App đổi cách dùng hay gửi dữ liệu Google thì phải sửa trang chính sách trước khi phát bản đó.

Client loại Desktop không giữ được bí mật: ai có bộ cài đều đọc được client secret. Google thiết kế loại này như vậy; phần bảo vệ nằm ở PKCE và
ở chỗ địa chỉ quay về chỉ có trên máy của người đăng nhập. Vì thế không dùng client này cho việc gì khác.

Client không có ai dùng trong 6 tháng bị Google tự xóa; Google gửi email báo trước 30 ngày.

## 3. Dựng bộ cài

Cần: Windows x64, `.venv` của repo, Node.js, và mọi thay đổi của phần được đóng gói đã commit.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/release/build.py                  # từ commit hiện tại, khoảng 4 phút
.\.venv\Scripts\python.exe -X utf8 scripts/release/build.py --dirty          # dựng thử cả phần chưa commit
.\.venv\Scripts\python.exe -X utf8 scripts/release/build.py --folder-only    # chỉ dựng thư mục, khoảng 1 phút
```

Lệnh này miễn phí: không index, không gọi model. Lần đầu nó tải Python, 72 gói, Inno Setup và bộ cài WebView2 (khoảng 160 MB) vào
`.release/cache/`. Mọi tệp đều đối chiếu SHA-256 đã ghim; riêng bộ cài WebView2 thì kiểm chữ ký số của Microsoft, vì Microsoft thỉnh thoảng đổi
tệp này. Inno Setup chạy ở chế độ portable, không cài gì vào máy.

- **Bộ cài** ở `.release/build/BK-Agent-Setup-<phiên bản>.exe`, khoảng 110 MB. Tệp `.sha256` cùng tên giữ mã để người tải đối chiếu.
- Thư mục chương trình ở `.release/build/BK-Agent/`, chạy được ngay bằng `python\pythonw.exe -X utf8 bk_agent.py`.
- `.release/build/files.txt` ghi từng tệp kèm hash. Dựng hai lần từ cùng một commit thì hai danh sách giống nhau.
- Dựng trong một worktree không có `data/corpus_sources/**/source.*` thì thêm `--originals <thư mục data/corpus_sources của repo chính>`.

Bản dựng dừng, không ra kết quả, khi: còn thay đổi chưa commit, một tệp tải về sai hash, có tệp ngoài danh sách, thấy key hoặc token, hoặc thấy một
chuỗi trong `forbidden.txt`.

### Đánh số phiên bản

Sửa `scripts/release/version.json` trước mỗi lần phát hành:

- `app`: `x.y.z`, luôn tăng.
- `corpus`: ngày của gói quy chế, dạng `2026.12.29`. Đổi bất kỳ tệp nào trong gói quy chế thì phải tăng số này; máy sinh viên chỉ tải gói có
  số mới hơn.
- `updates`: nơi app tìm bản mới và hai khóa được phép ký (mục 6). `publish.py keys` điền phần khóa; ngoài lần đó thì không sửa.

### Đổi phiên bản Python hoặc thư viện

- Python: sửa `PYTHON` và hash trong `PYTHON_ZIP` ở `build.py`. Hash lấy từ trang tải của python.org. Hai DLL Visual C++ (`MSVC`) phải cùng phiên
  bản với `vcruntime140.dll` của bản Python đó.
- Thư viện: sửa `requirements-release.txt` (phiên bản và hash), chạy cả bộ test bằng Python 3.14, rồi `tests/release`. Test này báo khi mã được
  đóng gói `import` một thư viện chưa có trong tệp.
- `proxy_tools` không có bản dựng sẵn trên PyPI nên bản dựng nằm trong `scripts/release/wheels/`.

## 4. Bộ cài làm gì

Kịch bản nằm ở `scripts/release/bk-agent.iss`.

- Cài cho đúng tài khoản Windows đang dùng, vào `%LOCALAPPDATA%\Programs\BK-Agent`, không hỏi quyền quản trị. Cần khoảng 0,5 GB. Máy thiếu
  WebView2 thì bộ cài của Microsoft tải phần này về; không có mạng thì app hỏi lại lúc mở.
- **Cài đè:** bản mới được chép vào thư mục con `.new` trong lúc bản cũ vẫn chạy. Chép xong, bộ cài yêu cầu app thoát như bấm «Thoát hẳn» rồi đổi
  chỗ hai bản; app ngưng khoảng 13 giây. Bấm Hủy, có lỗi hay mất điện ở bất kỳ lúc nào thì vẫn còn một bản nguyên vẹn: ngay lúc đó, hoặc sau
  lần chạy bộ cài kế tiếp nếu máy tắt đúng lúc đang đổi chỗ.
- **Dữ liệu người dùng** ở `%LOCALAPPDATA%\BK-Agent`: cài và cài đè chỉ để lại một bản của chính bộ cài trong thư mục con `updates`, để app quay
  lại được bản này. Lúc gỡ, `updates` luôn bị xóa; phần còn lại thì trình gỡ hỏi giữ hay xóa, gỡ im lặng thì luôn giữ.
- Nhật ký của mỗi lần cài ở `%TEMP%\Setup Log <ngày> #<số>.txt`. Sinh viên cài lỗi thì xin tệp này.

Tham số dòng lệnh, ngoài các tham số có sẵn của Inno Setup (`/VERYSILENT`, `/DIR=...`):

| Tham số | Tác dụng |
|---|---|
| `/OPEN=1` | Cài im lặng xong thì mở app |
| `/OPEN=tray` | Như trên, nhưng mở ở khay, không hiện cửa sổ |
| `/IFCLOSED=1` | App đang mở thì để yên, giữ bản cũ |

**Tự cài khi app ở khay** (`desktop/quiet_update.py`, chủ dự án 2026-12-31): cửa sổ đã đóng xuống khay 10 phút, bản mới đã tải xong và «Tự cập
nhật» đang bật thì app tự chạy bộ cài với `/VERYSILENT /OPEN=tray`. App hoãn lại khi còn việc dở (`app/core/idle.py`: câu đang trả lời, thẻ chờ
duyệt, tệp đang tải, trang của Trường đang mở…), có câu trả lời chưa xem, bản nháp còn hạn, hoặc chữ chưa gửi. Lúc bộ cài yêu cầu thoát, app xét lại lần
nữa: sinh viên vừa mở cửa sổ thì app không thoát, bộ cài kết thúc với mã 10 và một giờ sau mới thử lại. Đã đóng app mà vẫn không lên được bản
mới thì một ngày sau mới thử lại. Có từ bản phát hành sau 0.1.3; bản cũ hơn vẫn phải bấm nút hoặc chọn «Thoát hẳn» một lần.

Mã thoát 10: đã chép xong nhưng chưa đổi được sang bản mới, vì app đang mở hoặc chương trình khác đang giữ tệp; bản cũ vẫn dùng được.

**Sau mỗi lần sửa `bk-agent.iss` và trước mỗi lần phát hành**, chạy phép thử dưới đây. Nó cài, cập nhật, ngắt giữa chừng ở mọi chặng rồi gỡ một
chương trình tí hon trên máy này, khoảng một phút, và tự dọn. Windows coi nó là app khác («BK-Agent thử») nên bản thật không bị đụng tới.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/release/try_installer.py
```

Muốn thử cả bộ cài thật trên máy đang có bản thật thì dựng nó với tên «BK-Agent thử»:

```powershell
.\.venv\Scripts\python.exe -X utf8 -c "import sys; sys.path.insert(0, '.'); from scripts.release import installer; installer.pack(installer.BUILD / 'BK-Agent', 'BK-Agent-thu', Trial='1')"
```

## 5. Bảng kiểm trên máy khác

Dành cho người thử trên một máy chưa từng chạy BK-Agent. Chép bộ cài và tệp `.sha256` sang máy đó, làm lần lượt, ghi kết quả vào cột cuối.
Bước nào hỏng thì gửi lại ảnh màn hình, tệp `%TEMP%\Setup Log *.txt` (lỗi lúc cài) và gói chẩn đoán lấy ở Cài đặt → «Ứng dụng» → «Kiểm tra máy»
(lỗi trong app). App không mở được thì cửa sổ báo lỗi cũng có nút «Lưu gói chẩn đoán».

### Máy nào cũng làm

| # | Làm | Đạt khi | Kết quả |
|---|---|---|---|
| 1 | Mở PowerShell trong thư mục chứa bộ cài, chạy `Get-FileHash .\BK-Agent-Setup-*.exe` | Trùng với tệp `.sha256` | |
| 2 | Mở bộ cài. **Chụp lại từng cảnh báo** của trình duyệt và Windows: ảnh này đưa lên trang tải | Bấm **More info → Run anyway** thì cài được; Windows không hỏi mật khẩu quản trị | |
| 3 | Bấm «Tiếp theo» tới hết, để dấu ở «Mở BK-Agent» | App mở trang «Chào mừng bạn đến với BK-Agent» có ba phần: «Model AI», «Mô hình tìm kiếm quy chế», «Google Calendar» | |
| 4 | Ở «Model AI», chọn một nơi, dán key, bấm «Lưu và dùng» | Nhãn của phần này đổi thành «Sẵn sàng» | |
| 5 | Bấm «Tải về» ở «Mô hình tìm kiếm quy chế» (487 MB); đang tải thì tắt mạng khoảng một phút rồi bật lại | App tự tải tiếp phần còn lại; xong nhãn đổi thành «Đã có», không phải mở lại app | |
| 6 | Bấm «Bắt đầu dùng», hỏi «CPA bao nhiêu thì bị cảnh báo học tập?» | Có câu trả lời kèm nguồn; bấm nguồn thì mở đúng đoạn | |
| 7 | Khi bản dựng có `google-client.json`: vào Kết nối, nối Google Calendar | Trình duyệt mở trang của Google; đăng nhập xong app ghi đã kết nối | |
| 8 | Nhờ app lấy thời khóa biểu từ QLĐT, tự đăng nhập trong cửa sổ vừa mở | QLĐT mở trong một cửa sổ trình duyệt riêng; đăng nhập xong app đọc được thời khóa biểu | |
| 9 | Đóng cửa sổ, bấm biểu tượng ở khay; rồi «Thoát hẳn», mở lại từ Start | Cửa sổ hiện lại; mở lại còn đủ cuộc trò chuyện; chỉ một biểu tượng trên thanh tác vụ | |
| 10 | Chạy lại bộ cài trong lúc app đang mở | App tự đóng một lúc; mở lại còn đủ cuộc trò chuyện, key, mô hình tìm kiếm | |
| 11 | Gỡ trong **Settings → Apps**, chọn «Giữ lại», rồi cài lại | Dữ liệu cũ còn đủ | |
| 12 | Cài đặt → «Tệp trên máy», bật công tắc; hỏi «trong máy tôi có tài liệu về … không?»; chỉ một tệp Word và nhờ sửa một câu; bấm «Xem bản sửa» rồi «Tải về»; nhờ app gom vài tệp vào một thư mục con | App liệt kê đúng tệp; bản sửa mở trong app, tải về mở được bằng Word, tệp gốc không đổi; gom tệp thì hiện thẻ chỗ cũ → chỗ mới, bấm «Cho phép một lần» mới làm, «Hoàn tác» trả về như cũ | |
| 13 | Cài đặt → «Ứng dụng» → «Kiểm tra máy» | Không mục nào ghi «Cần sửa»; mở «Gói chẩn đoán» không thấy tên, mail hay key của mình | |
| 14 | Mở Task Manager → Details, kết thúc tiến trình `python.exe` hoặc `pythonw.exe` con có dòng lệnh chứa `mcp_servers.server`, chờ nửa phút | «Kiểm tra máy» lại ghi «Công cụ của agent» là «Tốt» | |
| 15 | Khi trang «Ứng dụng» ghi đã tải xong một bản mới: bấm «×», để máy yên 15 phút rồi mở lại app từ khay | Không có cửa sổ nào hiện lên trong lúc chờ; mở ra thấy «BK-Agent đã lên bản …», còn đủ cuộc trò chuyện | |
| 16 | Gỡ lần nữa, chọn «Xóa hết» | Không còn `%LOCALAPPDATA%\BK-Agent` và `%LOCALAPPDATA%\Programs\BK-Agent` | |

### Từng loại máy

| Máy | Làm thêm | Đạt khi | Kết quả |
|---|---|---|---|
| Windows 10 22H2 (`winver` ghi 19045) | Trước khi cài, xem **Settings → Apps** có «Microsoft Edge WebView2 Runtime» không | Có hay không thì app cũng mở được | |
| Tài khoản Windows có dấu và khoảng trắng | Tạo tài khoản cục bộ tên «Nguyễn Văn Thử», đăng nhập rồi cài. Cài thêm một skill có script: nén thư mục `user_skills/thu-excel-pdf/versions/1.0.0` của repo thành ZIP | Các bước 3, 6 đạt; nhờ app cộng một tệp Excel thì skill đó trả tổng | |
| Không có Chrome | Bước 8 | QLĐT mở bằng Edge | |
| Cổng bận | Mở một cửa sổ PowerShell, chạy lệnh ở dưới bảng, để nguyên rồi mở app | App mở bình thường | |
| Không có mạng | Bật chế độ máy bay rồi mở app, hỏi câu ở bước 6 | App vẫn mở; câu trả lời nói không kết nối được tới máy chủ của model | |
| Ổ C gần đầy (còn dưới 400 MB) | Chạy bộ cài | Bộ cài báo thiếu chỗ, không để lại gì | |
| Smart App Control đang bật (**Windows Security → App & browser control**) | Bước 2, 3 | Ghi lại Windows chặn tệp nào: đây là căn cứ để quyết việc ký số (C2) | |

```powershell
8000, 8001 | ForEach-Object { $l = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, $_); $l.Start(); $l }; Read-Host 'Đang giữ cổng, Enter để thả'
```

Đã thử tự động trên máy chủ dự án ngày 2026-12-29 (Windows 11, bộ cài thật): cài vào đường dẫn có dấu và khoảng trắng, cài đè khi app đang mở, bộ
cài hỏng giữa chừng, cổng 80, 8000, 8001 bận, mở QLĐT bằng Edge, gỡ kèm giữ hoặc xóa dữ liệu.

## 6. Phát hành

App đã cài đọc `latest.json` mỗi ngày một lần, ở địa chỉ `updates.url` trong `version.json`. Tệp này ghi bản app và gói quy chế mới nhất kèm cỡ và
SHA-256, và được ký. App bỏ qua tệp không mang chữ ký của một trong hai khóa trong `version.json`, và không bao giờ tự lùi phiên bản.

`publish.py` chuẩn bị và ký mọi thứ vào `.release/publish/`; **chủ dự án tự đăng** lên GitHub.

### Làm một lần, trước khi đưa bản cài cho bất kỳ ai

1. **Tạo khóa ký:**

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/release/publish.py keys
   ```

   Chép `signing-key-spare.txt` sang USB hoặc kho mật khẩu, mở lại xem đọc được, rồi xóa khỏi máy này. Commit `version.json`, trong đó
   giờ có hai khóa công khai. Bản cài dựng trước bước này không có khóa nên không bao giờ tự cập nhật được.
2. **Mở repo phát hành.** Chủ dự án chọn repo `BK_agent` (2026-12-30) và `version.json` đã trỏ tới đó. App tải tệp mà không đăng nhập, nên
   repo phải công khai.
   - Repo đó đang riêng tư và có code thì đừng bật công khai khi chưa xem lại: cả lịch sử commit cũng thành công khai, kể cả thứ đã
     xóa ở commit sau.
   - Nếu xem lại mà không muốn công khai lịch sử đó: tạo một repo mới chỉ để phát hành, có một README (repo trống thì chưa tạo release được), rồi sửa `updates.url` theo
     tên repo đó. Sửa trước khi đưa bản cài cho người khác: bản đã cài chỉ biết địa chỉ cũ.
3. **Đừng bật «Immutable releases»** trong cài đặt của repo. Release đã khóa thì không thay được `latest.json`.

### Mỗi bản app

1. Tăng `app` trong `version.json` và viết mục `## <phiên bản>` trong `scripts/release/whats_new.md`: sinh viên thấy đúng những dòng này trong app
   và trên trang tải, tối đa 4.000 ký tự. Commit.
2. Dựng (mục 3), chạy `try_installer.py` (mục 4), rồi thử cài đè lên bản đang phát hành.
3. Chuẩn bị và ký:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/release/publish.py app
   ```

4. Trên GitHub, tạo release với tag **`v<phiên bản>`**. Đính kèm bộ cài và tệp `.sha256`; dán nội dung `trang-tai.md` vào phần mô tả.
5. **Sau đó** mới tới release có tag cố định **`cap-nhat`** (lần đầu thì tạo): tải `latest.json` đang ở đó về giữ lại, xóa nó, rồi đính kèm tệp mới trong
   `.release/publish/cap-nhat/`. Bỏ chọn «Set as the latest release» để người vào trang vẫn thấy bộ cài đầu tiên. Làm ngược thứ tự thì app
   được báo có bản mới mà chưa có tệp để tải.
6. Kiểm lại đúng như app sẽ tải, rồi commit `scripts/release/published.json`:

   ```powershell
   .\.venv\Scripts\python.exe -X utf8 scripts/release/publish.py check
   ```

### Chỉ có quy chế mới

Tăng `corpus` trong `version.json` rồi commit cùng quy chế, không cần dựng bộ cài. Chạy `publish.py corpus`, đính kèm tệp ZIP vào release tag
**`quy-che-<ngày>`** (cũng bỏ chọn «Set as the latest release»), rồi làm bước 5 và 6 ở trên. Cây làm việc không có tệp gốc của nguồn thì thêm `--originals`
như ở mục 3.

Gói mới có thứ mà bản app cũ không đọc được thì tăng `NEEDS_APP` trong `scripts/release/corpus.py` trong cùng commit: app cũ hơn sẽ bỏ qua gói đó.

### Khi có chuyện

| Chuyện | Cách làm |
|---|---|
| Bản vừa đăng bị lỗi | Đính kèm lại `latest.json` cũ đã giữ ở bước 5: từ lần kiểm tra kế tiếp, máy chưa cập nhật không lên bản đó nữa. Sửa lỗi rồi phát hành **số cao hơn**; app không nhận số thấp hơn, và đừng thay tệp của số đã đăng |
| Bản mới không mở được trên máy sinh viên | Mở hỏng hai lần liền thì app mời quay lại bản trước, và không mời lại bản hỏng |
| Mất khóa chính (hỏng máy, cài lại Windows) | Ký bằng khóa dự phòng: thêm `--key <đường dẫn tệp>` vào `publish.py app` hoặc `corpus` |
| Lộ một khóa | Đổi ngay mật khẩu GitHub: kẻ có khóa còn phải đăng được lên repo thì mới lừa được app. Chưa có lệnh đổi khóa; bản đang cài chỉ nhận hai khóa cũ |
| Mất cả hai khóa | Không cập nhật được cho bản đang cài nữa: sinh viên phải tự tải bộ cài mới |

### Dữ liệu cũ phải đọc được

Quay lại bản trước không đụng tới dữ liệu, nên bản trước phải đọc và ghi được tệp mà bản mới đã mở. Vì thế migration SQLite **chỉ được thêm**
([db_schema.md](db_schema.md) mục 5), và tệp cài đặt chỉ được thêm mục. App có sao lưu trước mỗi lần cập nhật ([data_retention.md](data_retention.md)),
nhưng không tự khôi phục bản đó khi quay lại.

### Trước khi mở cho mọi sinh viên

Đưa bản thử cho 5–10 người thì chỉ cần phần «Làm một lần» và bảng kiểm mục 5. Trước khi mở rộng, đủ cả danh sách này:

- [ ] Bảng kiểm ở mục 5 đạt trên ít nhất một máy Windows 10, một máy Windows 11 không có Python và một tài khoản có dấu.
- [ ] Đã phát hành thật một bản rồi một bản cao hơn: máy cài bản trước tự lên bản sau, dữ liệu còn đủ.
- [ ] Đã quyết lại việc ký số, sau khi thử trên máy bật Smart App Control. Bản thử thì không ký (C2, chủ dự án chốt 2026-12-30).
- [ ] Đã thử model khuyên dùng (Gemini) bằng key thật, cả câu hỏi quy chế lẫn việc gọi tool.
- [ ] Đã có tên miền cho trang chủ và chính sách riêng tư: Google cần để xác minh (C3, chưa mua cho tới lúc này).
- [ ] Google đã xác minh app (mục 2). Chưa xác minh thì tối đa 100 người nối được Google Calendar.
- [ ] Khóa ký dự phòng đã cất ngoài máy này và mở lại đọc được.
- [ ] Đã có bản quyền Visual Studio Community cho hai DLL của Microsoft, và đã đọc lại `licenses\THIRD-PARTY.txt` của bản dựng (mục 7).
- [ ] Trang tải ghi rõ đây không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội (`publish.py` đã viết sẵn trong `trang-tai.md`).
- [ ] Trang tải có ảnh chụp cảnh báo của Windows và cách đi tiếp (bước 2 của bảng kiểm).

## 7. Giấy phép của phần đi kèm

`licenses\THIRD-PARTY.txt` trong thư mục cài liệt kê mọi thư viện cùng giấy phép; `build.py` viết tệp này mỗi lần dựng. Ba chỗ cần nhớ:

- **`msvcp140.dll`, `msvcp140_1.dll`**: Microsoft cho phát hành lại với người có giấy phép Visual Studio (bản Community miễn phí cũng được). Chủ dự
  án cần có một bản trước khi phát hành rộng.
- **pystray** (LGPLv3): nằm trong thư mục cài ở dạng mã nguồn nên người dùng thay được, đúng yêu cầu của giấy phép.
- **Quy chế**: 16 tệp `tk-*` lấy từ nguồn ngoài Trường vẫn đi kèm, theo quyết định của chủ dự án ngày 2026-12-29.

## Công cụ đọc ảnh (release `cong-cu`)

Nút «Tải công cụ đọc ảnh» (`app/skill_runtime/document_reader/ocr_tool.py`) tải
`https://github.com/DinhThuong-Tee/BK_agent/releases/download/cong-cu/tesseract-5.5.3-vie.zip`. Bộ cài không kèm tệp này.

1. `.\.venv\Scripts\python.exe -X utf8 -m scripts.release.ocr_tool` dựng `.release/publish/cong-cu/tesseract-5.5.3-vie.zip`
   từ `.tools/Tesseract` và in dung lượng, SHA-256 (cùng đầu vào thì cùng từng byte).
2. `.\.venv\Scripts\python.exe -X utf8 -m scripts.release.ocr_sources` tải mã nguồn đã ghim trong
   `scripts/release/ocr_sources.json` và dựng `tesseract-5.5.3-vie-source.zip` cùng thư mục (khoảng 134 MB).
3. Chủ dự án tạo release tag `cong-cu` trên repo `BK_agent` và tải **cả hai tệp** lên. Chưa đăng thì nút báo nơi tải không
   còn tệp.

Giấy phép (rà ngày 2026-12-30): `libjbig-0.dll` (JBIG-KIT, GPL-2.0 hoặc bản sau; `libtiff` cần nó) nên cả gói công cụ được
phát hành lại theo GPL-3.0. BK-Agent chỉ gọi nó như một chương trình riêng nên không bị ràng buộc theo. Văn bản giấy phép
và `THIRD-PARTY.txt` ở `scripts/release/licenses/ocr/`, được đóng vào gói. Nghĩa vụ kèm theo: **chừng nào tệp công cụ còn
tải được thì tệp mã nguồn cũng phải còn ở cùng release.** `libgcc`/`libstdc++` theo GCC Runtime Library Exception, mã nguồn
dẫn sang Debian. Đây là việc đối chiếu kỹ thuật, không phải ý kiến của luật sư.

Đổi bản Tesseract thì phải rà lại giấy phép và mã nguồn (`licenses/ocr/`, `ocr_sources.json`), đổi tên tệp, `NAME`, dung lượng và SHA-256 trong `ocr_tool.py`; tệp cũ để nguyên trên release cho
các bản app cũ. `tests/document_reader/test_ocr_tool.py` kiểm gói dựng ra khớp với số ghim.

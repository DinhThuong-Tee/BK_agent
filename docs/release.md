# Dựng và phát hành bản đóng gói

Dành cho chủ dự án, người dựng và đăng bản cài. Lý do của từng lựa chọn nằm ở [packaging_plan.md](packaging_plan.md).

## 1. Thư mục riêng, không bao giờ vào git

`%USERPROFILE%\.bk-agent\release\` giữ những thứ bản dựng cần mà repo không được chứa. Nên có một bản sao ở nơi khác (USB, kho mật khẩu).

| Tệp | Để làm gì | Ai tạo |
|---|---|---|
| `forbidden.txt` | Mỗi dòng một chuỗi không được lọt vào bản phát hành: email, mã số sinh viên, tên tài khoản Windows. Thấy chuỗi nào thì bản dựng dừng | đã tạo ngày 2026-12-29, chủ dự án xem lại và thêm bớt |
| `google-client.json` | Client Google dùng chung cho mọi sinh viên (mục 2) | chủ dự án |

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
   quyết định có phải xác minh app hay không.
5. Vào **Audience**, bấm **Publish app** để chuyển sang **In production**. Để ở **Testing** thì phải thêm email của từng sinh viên, và mỗi lần
   đăng nhập hết hạn sau 7 ngày. Khi chưa xác minh, sinh viên thấy cảnh báo «Google hasn't verified this app» (bấm **Advanced → Go to
   BK-Agent**), và tối đa 100 người mới được dùng.
6. Vào **Clients → Create client**:
   - Application type: **Desktop app**.
   - Tích **Use this client for an AI-powered agent**: BK-Agent đúng là agent làm việc thay người dùng, và mục này không đổi được sau khi tạo.
   - Bấm **Create**, rồi **Download JSON** ngay trong hộp hiện ra. Google chỉ cho xem client secret một lần này.
7. Đổi tên tệp vừa tải thành `google-client.json`, chép vào `%USERPROFILE%\.bk-agent\release\`, rồi dựng lại (mục 3).

Client loại Desktop không giữ được bí mật: ai có bộ cài đều đọc được client secret. Google thiết kế loại này như vậy; phần bảo vệ nằm ở PKCE và
ở chỗ địa chỉ quay về chỉ có trên máy của người đăng nhập. Vì thế không dùng client này cho việc gì khác.

Client không có ai dùng trong 6 tháng bị Google tự xóa; Google gửi email báo trước 30 ngày.

## 3. Dựng thư mục cài

Cần: Windows x64, `.venv` của repo, Node.js, và mọi thay đổi của phần được đóng gói đã commit.

```powershell
.\.venv\Scripts\python.exe -X utf8 scripts/release/build.py            # từ commit hiện tại, khoảng 1 phút
.\.venv\Scripts\python.exe -X utf8 scripts/release/build.py --dirty    # dựng thử cả phần chưa commit
```

Lệnh này miễn phí: không index, không gọi model. Lần đầu nó tải Python và 72 gói (khoảng 150 MB) vào `.release/cache/`, mọi tệp đều đối chiếu
SHA-256 đã ghim.

- Kết quả ở `.release/build/BK-Agent/`, chạy được ngay bằng `python\pythonw.exe -X utf8 bk_agent.py`.
- `.release/build/files.txt` ghi từng tệp kèm hash. Dựng hai lần từ cùng một commit thì hai danh sách giống nhau.
- Dựng trong một worktree không có `data/corpus_sources/**/source.*` thì thêm `--originals <thư mục data/corpus_sources của repo chính>`.

Bản dựng dừng, không ra kết quả, khi: còn thay đổi chưa commit, một tệp tải về sai hash, có tệp ngoài danh sách, thấy key hoặc token, hoặc thấy một
chuỗi trong `forbidden.txt`.

### Đánh số phiên bản

Sửa `scripts/release/version.json` trước mỗi lần phát hành:

- `app`: `x.y.z`, luôn tăng.
- `corpus`: ngày của gói quy chế, dạng `2026.12.29`. Đổi bất kỳ tệp nào trong gói quy chế thì phải tăng số này; máy sinh viên chỉ tải gói có
  số mới hơn.

### Đổi phiên bản Python hoặc thư viện

- Python: sửa `PYTHON` và hash trong `PYTHON_ZIP` ở `build.py`. Hash lấy từ trang tải của python.org. Hai DLL Visual C++ (`MSVC`) phải cùng phiên
  bản với `vcruntime140.dll` của bản Python đó.
- Thư viện: sửa `requirements-release.txt` (phiên bản và hash), chạy cả bộ test bằng Python 3.14, rồi `tests/release`. Test này báo khi mã được
  đóng gói `import` một thư viện chưa có trong tệp.
- `proxy_tools` không có bản dựng sẵn trên PyPI nên bản dựng nằm trong `scripts/release/wheels/`.

## 4. Giấy phép của phần đi kèm

`licenses\THIRD-PARTY.txt` trong thư mục cài liệt kê mọi thư viện cùng giấy phép; `build.py` viết tệp này mỗi lần dựng. Ba chỗ cần nhớ:

- **`msvcp140.dll`, `msvcp140_1.dll`**: Microsoft cho phát hành lại với người có giấy phép Visual Studio (bản Community miễn phí cũng được). Chủ dự
  án cần có một bản trước khi phát hành rộng.
- **pystray** (LGPLv3): nằm trong thư mục cài ở dạng mã nguồn nên người dùng thay được, đúng yêu cầu của giấy phép.
- **Quy chế**: 16 tệp `tk-*` lấy từ nguồn ngoài Trường vẫn đi kèm, theo quyết định của chủ dự án ngày 2026-12-29.

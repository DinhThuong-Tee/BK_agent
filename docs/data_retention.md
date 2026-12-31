# Giữ, dọn và sao lưu dữ liệu

`data/` và `logs/` nằm trong `HOME` (`app/core/paths.py`): gốc repo khi chạy từ repo, `%LOCALAPPDATA%\BK-Agent` ở bản đóng gói.

Tài liệu này liệt kê những gì BK-Agent ghi vào `data/` và `logs/` khi chạy, cho biết loại nào có thể phình theo thời
gian và chính sách giữ hay dọn của từng loại. Kích thước đo trên máy của chủ dự án ngày 2026-12-16. Bản đóng gói ghi
thêm `backups/`, `updates/` và `corpus/`: xem [Chỉ có ở bản đóng gói](#chỉ-có-ở-bản-đóng-gói).

Việc dọn chạy nền, lúc app khởi động và sau đó mỗi giờ, trong vòng việc nền `app/core/background_jobs.py` (`app/main.py` gắn các việc này
bằng `background_jobs.add`):

- `app/core/retention.py` (`run_due` → `cleanup`): xoay vòng `logs/query.log`, xóa chữ tệp đính kèm đã hết hạn và
  xóa thư mục cài dở đã cũ, xóa bản sửa của tệp trên máy và những gì giữ để hoàn tác khi quá hạn;
- `app/skill_runtime/wayfinding/image_cleanup.py`: dọn ảnh dẫn đường.

Mỗi bước dọn mà lỗi chỉ được ghi log rồi bỏ qua; nó không làm app dừng và không chặn các bước dọn khác.

## Những thứ không bao giờ tự động xóa

Việc dọn chỉ đụng tới đúng các đường dẫn ghi trong các bảng bên dưới. Những thứ sau không bao giờ bị xóa tự động; chỉ
sinh viên mới xóa được, trên giao diện của app hoặc khi chọn «Xóa hết» lúc gỡ bản đóng gói:

- **Hồ sơ học tập:** `private_graph.sqlite3` (graph dữ kiện, tài liệu, điểm), `tkb/` (thời khóa biểu đã lưu),
  `planner.sqlite3`, cùng tài liệu dự án và ghi chú dự án trong `chat.sqlite3` và `memories/projects/`.
- **Lịch:** `telegram-calendar.sqlite3` (lịch; tên tệp giữ từ trước khi bỏ Telegram).
- **Khóa và token:** `model-keys.bin`, `google-calendar-token.bin`, `student-mail-*-token.bin`,
  các tệp `*-client.json`, `client_secret_*.json`, và hồ sơ trình duyệt `webview/`, `hust-browser/`,
  `hust-browser-msedge/` (giữ cookie đăng nhập).
- **Cài đặt:** `computer-files.json` (công tắc xem tệp trên máy), `model-settings.json`, `personalization.json`, `SOUL.md`, `desktop-state.json`, `ports.json` (hai cổng
  bản đóng gói đang dùng; bản chạy từ repo không có tệp này),
  và bộ nhớ `memories/USER.md` / `memories/MEMORY.md`.
- **Lịch sử chat:** các tin nhắn, bản tóm tắt và chỉ mục tìm kiếm trong `chat.sqlite3`. Chúng chỉ mất khi sinh viên
  xóa cuộc trò chuyện.

`tests/core/test_retention.py::test_records_calendar_keys_and_settings_are_never_touched` kiểm điều này: nó cho
`cleanup` chạy với mốc giờ mười năm sau và trần log 1 byte, rồi đòi mọi tệp trong danh sách trên vẫn còn nguyên.

## Từng loại và chính sách

Cột «Trước 2026-12-16» cho biết loại đó đã có giới hạn trước khi làm việc này chưa. Dòng ghi **mới** là giới hạn
vừa thêm.

| Loại | Nơi lưu (ai ghi) | Kích thước hiện tại | Trước 2026-12-16 | Chính sách |
|---|---|---|---|---|
| Log của app | `logs/app.log` (`run_local.configure_logging`, `RotatingFileHandler`) | 113 KB | Đã có | Tối đa 2 MB × (1 + 3 bản cũ `app.log.1`…`.3`), tức khoảng 8 MB. Chạy bằng `uvicorn` trần thì không có tệp này. |
| Log GraphRAG | `logs/query.log` (tiến trình con `graphrag query` ghi nối và không tự xoay vòng) | 1,6 MB + `query.log.1` 2,1 MB | Chỉ xoay lúc khởi động | **Mới:** xoay thêm mỗi giờ khi app đang chạy (`retention.rotate_if_large`). Quá 2 MB thì đổi tên thành `.1`…`.3`, tối đa khoảng 8 MB. Tệp đang bị khóa thì để lần sau. |
| Log skill | `logs/skills.log` (`app/skill_runtime/custom_skills/skills.py`) | Chưa có | Đã có | 1 MB × (1 + 2 bản cũ). |
| Chữ tệp đính kèm (OCR ảnh, tệp TXT/CSV/MD) | Bảng `attachments` trong `chat.sqlite3`, hoặc `chat_attachments` trên PostgreSQL (`app/skill_runtime/document_reader/attachments.py`) | 4 dòng, khoảng 3 KB; cả 4 đã hết hạn | Hết hạn sau 1 giờ, nhưng chỉ bị xóa khi có tệp tải lên kế tiếp | **Mới:** dòng hết hạn bị xóa mỗi giờ (`chat_store.purge_attachments`). Ảnh và tệp gốc không được lưu ra đĩa, chỉ giữ chữ đọc được; ngoại lệ duy nhất là file thời khóa biểu của kỳ, được giữ ở `data/tkb/` cho tới khi người dùng xóa (2026-12-24). |
| Ảnh dẫn đường | `data/wayfinding/out/*.png` (`mcp_servers/services/wayfinding/render.py`) | 19 ảnh, 6,4 MB | Đã có | Xóa ảnh hơn 30 ngày không được mở (`WAYFINDING_IMAGE_MAX_DAYS`). Khi thư mục vượt 100 MB (`WAYFINDING_IMAGE_MAX_MB`), xóa ảnh cũ nhất trước. Giữ: ảnh mà câu trả lời trong 24 giờ qua còn trỏ tới, ảnh nền, ảnh mới vẽ trong 10 phút. Xóa tệp `.tmp` cũ hơn 1 giờ. |
| Receipt yêu cầu chat | Bảng `receipts` trong `chat.sqlite3` | 171 dòng | Đã có | Xóa sau 30 ngày (`chat_store.prune_receipts`, tối đa mỗi giờ một lần). |
| Thư mục cài dở | `data/ollama/.install-*`, `data/python-wasi/python-wasi-*` | Không có | Chỉ dọn khi lần cài kết thúc bình thường | **Mới:** xóa thư mục cũ hơn 24 giờ (`retention.remove_stale_staging`). Thư mục đó chỉ còn lại khi tiến trình bị ngắt giữa lúc cài. |
| Bản sửa của tệp trên máy | `data/file-copies/<id>/` (`app/core/file_copies.py`) | Chưa có | Chưa có tính năng này | Mỗi bản có tệp gốc, bản sửa và trang đã dựng ([computer_files.md](computer_files.md)). Giữ 30 ngày và tối đa 50 bản mới nhất (`file_copies.cleanup`). Bản sinh viên đã tải về không bị dọn. |
| Tệp agent đã xóa, chuyển trên máy | `data/file-changes/<id>/` (`app/core/file_changes.py`) | Chưa có | Chưa có tính năng này | Để hoàn tác. Giữ 30 ngày và tối đa 50 lần mới nhất (`file_changes.cleanup`). Tệp của sinh viên không bao giờ bị dọn. |
| Mail đã gửi (chống gửi lặp) | `data/student-mail-sent.json` (`mail_send.py`) | Chưa có | Đã có | Chỉ giữ dấu băm của mail gửi trong 24 giờ qua. |
| Bộ nhớ: chờ duyệt | `data/memories/pending.json` | Vài trăm byte | Đã có | Tối đa 50 mục. |
| Bộ nhớ: dreaming | `memories/DREAMS.md`, `memories/dreams/` | Vài chục KB | Đã có | Nhật ký giữ 30 đoạn; bản sao `MEMORY.md` giữ 7 bản (`memory/dreaming.py`). |
| Bộ nhớ: bài học skill | `memories/skills/<id>.md`, `pending.json` | Vài KB | Đã có | 1.200 ký tự mỗi skill; tối đa 50 đề xuất. |
| Bộ nhớ: ghi chú | `memories/USER.md`, `MEMORY.md`, `projects/<id>.md` | Khoảng 3 KB | Đã có | Mỗi kho có trần số ký tự (`memory/store.py`, `config`: `USER.md` 1.400, `MEMORY.md` 2.200); lần thêm làm vượt trần bị từ chối, model phải xóa hoặc rút gọn trước. Đây là cài đặt và hồ sơ, không tự xóa. |
| Bản chụp bộ nhớ | Trạng thái phiên (`sessions.state`, khóa `memory_snapshot`) trong `chat.sqlite3` | 49 phiên | Đã có | Mỗi cuộc trò chuyện một bản, có trần ký tự như kho bộ nhớ. Mất khi xóa cuộc trò chuyện. |
| Kết quả đọc dùng lại | Trạng thái phiên (`state['read_cache']`, `agent/read_cache.py`) | Nằm trong `sessions` | Đã có | Chỉ giữ kết quả của 5 câu hỏi gần nhất (`READ_CACHE_TURNS`), mỗi kết quả tối đa 60 phút (`READ_CACHE_MINUTES`). Kết quả dài hơn 16.000 ký tự thì không giữ. |
| Đếm lượt dùng model | `data/model-usage.json` | 75 B | Đã có | Chỉ giữ số đếm của ngày hiện tại. |
| Công tắc «Cho agent ngoài gọi» | `data/mcp-switches.json` (`app/core/mcp/server_link.py`, trang MCP ghi) | Chưa đo | Chưa có loại này | Mỗi server con một giá trị bật/tắt, ghi đè. |
| Đánh dấu so sánh thời khóa biểu | `data/timetable-compare-seen.json` | Chưa có | Đã có | Một mục duy nhất, bị ghi đè. |
| Lịch sử chat | `chat_messages`, `chat_summaries`, `chat_search`, `chat_labels` (tên, ghim) trong `chat.sqlite3` (tổng 2,3 MB) | 342 tin, 48 cuộc trò chuyện | Không áp dụng | Không tự xóa, vì là nội dung của sinh viên. Sinh viên xóa từng cuộc trò chuyện trên giao diện. SQLite không tự thu nhỏ tệp sau khi xóa. |
| Hồ sơ WebView | `data/webview/` (pywebview / WebView2) | 81 MB, trong đó `Cache` + `Code Cache` 43 MB | Do Chromium quản lý | Không dọn tay. Chromium tự giới hạn cache HTTP và cache mã. Thư mục còn giữ cookie, giao diện và localStorage. |
| Hồ sơ trình duyệt QLĐT | `data/hust-browser/` (Playwright, `qldt_portal.py`); máy không có Chrome thì mở bằng Edge, hồ sơ ở `data/hust-browser-msedge/` | 76 MB, trong đó cache 55 MB | Do Chromium quản lý | Không dọn tay, vì thư mục giữ phiên đăng nhập cổng trường (khóa). Chromium tự giới hạn cache. |
| Hồ sơ trình duyệt của khách | `data/guest-browser/guest-*` (`guest_portal.py`: agent ngoài nhờ đọc cổng trường, `mcp_servers/DECISIONS.md` D33) | Không có | Chưa có loại này | Mỗi lần đọc một hồ sơ mới, xóa ngay khi đọc xong. App bị tắt giữa lúc đọc thì lần đọc sau xóa phần sót lại; dọn mỗi giờ xóa hồ sơ cũ hơn 24 giờ (`retention.remove_stale_staging`). |
| Ollama và model cục bộ | `data/ollama/` | 8,3 GB | Do sinh viên quyết định | Chỉ tải khi sinh viên bấm «Tải về Ollama». Muốn bỏ model thì gỡ nó trong Ollama. App không tự xóa model. |
| Runtime sandbox | `data/python-wasi/<phiên bản>/` | 65 MB | Cố định | Mỗi phiên bản một bản. Thư mục staging cũ được dọn như dòng «Thư mục cài dở». |

## Chỉ có ở bản đóng gói

Nằm trong `HOME`, ngang hàng với `data/`, trừ khi ghi rõ. Chạy từ repo thì không có thứ nào trong bảng này.

| Loại | Nơi lưu (ai ghi) | Chính sách |
|---|---|---|
| Bản sao lưu app tự giữ | `backups/bk-agent-<ngày>-<giờ>.zip` (`app/core/backup.py`): trước mỗi lần cài bản mới và trước mỗi lần khôi phục | Giữ 3 bản mới nhất. Lúc khôi phục, bản đang được khôi phục không bị xóa dù đã cũ hơn 3 bản đó. |
| Tệp sao lưu sinh viên vừa chọn | `backups/tu-tep.zip` | Xóa ở lần mở app sau, đã khôi phục hay chưa. |
| Bộ cài | `updates/BK-Agent-Setup-<phiên bản>.exe` (app tải về, hoặc bộ cài tự chép vào khi cài xong) | Giữ bản đang dùng, bản trước đó (để quay lại) và bản mới đang chờ cài; bộ cài khác bị xóa mỗi lần mở app (`setup_program.keep_only`). |
| Đang tải dở | `updates/*.part`, `updates/quy-che-<ngày>.zip` | Tải tiếp ở lần sau, kể cả khi đã đóng app. Gói quy chế xóa ngay khi giải nén xong. |
| Quy chế tải về | `corpus/<ngày>/` | Bản mới có hiệu lực ở lần mở app sau; khi đó bản cũ hơn bị xóa (`regulations.clean`). Gói đi kèm bộ cài nằm trong thư mục chương trình, không bị đụng. |
| Trạng thái cập nhật | `data/updates.json` (`updates/service.py`) | Ghi đè: công tắc «Tự cập nhật», lần kiểm tra gần nhất, bản mới nhất đã thấy và lần tự cài từ khay gần nhất. |
| Văn bản sinh viên tự thêm | `data/user_corpus/u-<mã>/` (`school_updates/store.py`): chữ đã tách và `meta.json` | Giữ tới khi sinh viên xóa ở Cài đặt → «Văn bản mới», hoặc bản quy chế mới đã có văn bản đó (`service.drop_official`). Không giữ tệp gốc tải về. Nằm trong tệp sao lưu và tệp xuất. |
| Danh sách văn bản Trường mới đăng | `data/user_corpus/state.json` (`school_updates/service.py`) | Ghi đè mỗi lần kiểm tra: tối đa 300 mục, công tắc «Tự kiểm tra», lỗi và các địa chỉ đã thấy. |
| Công cụ đọc ảnh | `data/tools/Tesseract/` (`document_reader/ocr_tool.py`), chỉ khi sinh viên bấm tải | Giữ lại cả khi «xóa hết dữ liệu» (tải lại được, như Ollama). Không nằm trong tệp sao lưu. |
| Đếm lần mở | `data/opening.json` (`updates/opening.py`) | Ghi đè: bản mở gần nhất, bản trước đó, số lần mở hỏng liên tiếp và bản sinh viên đã từ chối. |
| Việc chờ lần mở sau | `asked.json` (`backup.ask_for`) | Có khi sinh viên bấm khôi phục hoặc xóa hết; xóa khi làm xong. Bị ngắt giữa chừng thì lần mở sau làm lại từ đầu. |
| Đã qua trang chào mừng | `data/welcomed` | Tệp rỗng, giữ mãi. |
| Nhật ký cài bản mới | `logs/setup.log` | Mỗi lần app chạy bộ cài thì ghi đè. |

### Tệp sao lưu có gì

`backup.belongs` quyết định từng tệp; tệp xuất từ trang «Ứng dụng» và bản app tự giữ có nội dung như nhau.

- **Có:** `data/`, `user_skills/` và `user_mcp/`, tức cuộc trò chuyện, lịch, hồ sơ học tập, ghi nhớ, cài đặt, skill và MCP server
  tự thêm. Tệp SQLite được chép qua SQLite nên app vẫn chạy trong lúc sao lưu.
- **Không có:** key, token và các tệp `*-client.json`, `client_secret_*.json` ở `data/`. Windows mã hóa key và token cho riêng tài
  khoản đó, đem sang máy khác không đọc được.
- **Không có:** hồ sơ trình duyệt (`webview/`, `hust-browser*/`, `guest-browser/`), thứ tải lại được (`ollama/`, `python-wasi/`), ảnh dẫn
  đường, `mcp_results/`, log, và trạng thái chỉ đúng trên máy này (`ports.json`, `desktop-state.json`, `opening.json`,
  `updates.json`, `welcomed`).

Khôi phục thay các tệp thuộc nhóm «Có» bằng bản trong ZIP; key và đăng nhập đang có trên máy được giữ. App từ chối tệp do
bản mới hơn tạo ra, và tệp có thứ không thuộc nhóm «Có».

### Xóa hết

- **Trang «Ứng dụng»** (`backup._erase`, làm ở lần mở app sau): xóa `logs/`, `user_skills/`, `user_mcp/`, `backups/` và mọi thứ trong
  `data/` trừ `ollama/`, `python-wasi/`, `opening.json`, `updates.json`. Mô hình tìm kiếm (`.cache/`), `updates/` và `corpus/` cũng còn,
  vì chúng không nói gì về sinh viên.
- **Gỡ app** (`scripts/release/bk-agent.iss`): `updates/` luôn bị xóa. Phần còn lại chỉ bị xóa khi sinh viên chọn «Xóa hết»; gỡ
  im lặng thì luôn giữ.

## Không do app ghi khi chạy

Các thư mục sau nằm trong `data/` nhưng do script phát triển tạo, không phải app khi đang chạy:

- `corpus_sources/` (261 MB), `corpus_updates/`, `corpus_review/`, `input_prepared/`, `input_archive/`,
  `source_registry.*`, `input_published_manifest.json`;
- `wayfinding/preview/`, `wayfinding/review/`, `wayfinding/*_raw.json`;
- `langfuse/langfuse.env`;
- các tệp PDF/DOC lẻ ở gốc `data/`;
- `chat.sqlite3.bak`, bản sao lưu làm tay trước một lần đổi lược đồ.

Kích thước của chúng không tăng khi dùng app, và việc dọn không đụng tới chúng. Kho văn bản theo quy tắc trong
`scripts/CLAUDE.md`. Riêng `data/input_archive/` thì không bao giờ được động vào.

## Kiểm tra

- `tests/core/test_retention.py` chạy trên thư mục tạm và kiểm các điều sau:
  - `query.log` được xoay khi vượt trần; `app.log` không bị đụng;
  - chữ tệp đính kèm hết hạn bị xóa mà lịch sử chat vẫn còn; khi kho chat là PostgreSQL thì lệnh xóa đi tới đó;
  - chỉ thư mục cài dở đủ cũ mới bị xóa;
  - một bước lỗi không chặn các bước khác;
  - không đụng hồ sơ học tập, lịch, khóa và cài đặt;
  - lịch chạy: một lần lúc khởi động, sau đó mỗi giờ.
- `tests/wayfinding/test_image_cleanup.py`: dọn ảnh dẫn đường.
- `tests/updates/test_backup.py`: sao lưu, khôi phục, xóa hết; `tests/updates/test_service.py`, `test_opening.py`: bộ cài và quy chế nào
  được giữ.
- `tests/core/test_review_core_infra.py::test_large_library_log_is_rotated_at_start`: `rotate_if_large`.
- `tests/conftest.py` thay `retention.run_due` bằng hàm rỗng và trỏ `DATA_DIR` / `LOG_DIR` sang thư mục tạm, nên
  khi chạy test, app không bao giờ dọn `data/` hay `logs/` thật.

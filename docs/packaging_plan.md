# Kế hoạch: bản đóng gói để sinh viên HUST tự tải về dùng

Trạng thái: chủ dự án đã đồng ý hướng làm và các quyết định ở mục 2 (2026-12-29). Viết ngày
2026-12-29. Bước nào đã làm: xem bước 8 trong [bk_agent_progress.md](bk_agent_progress.md).

Đây là bản chi tiết của **bước 8 («Đóng gói»)** trong [desktop_agent_plan.md](desktop_agent_plan.md), chia thành
8a–8h. Chỗ nào khác bước 8 cũ thì theo file này. Điều nào nằm ở mục «Thử trước» hoặc ghi «chưa thử» là chưa kiểm chứng
được từ code hay tài liệu: thử xong mới làm tiếp phần dựa vào nó.

Ba từ dùng trong file này:

- **Bản đóng gói:** app cài từ bộ cài, trên máy không có Python và không có repo.
- **Bản chạy từ repo:** cách chạy hiện nay, `bk_agent.py` với `.venv`. Kế hoạch giữ nguyên hành vi của nó, trừ chỗ ghi rõ.
- **Gói quy chế:** văn bản, link nguồn, lịch năm học và chỉ mục tìm kiếm, phát hành riêng với app.

## 1. Đích

Sinh viên tải một tệp cài, bấm cài, chọn model rồi dùng. Không cần Python, không gõ lệnh, không cần quyền quản trị.

| Yêu cầu của chủ dự án | Nghĩa trong kế hoạch này | Bước |
|---|---|---|
| Agent tự linh hoạt trong quản trị dữ liệu, bộ nhớ, thư mục | Dữ liệu người dùng nằm riêng khỏi chương trình và được sao lưu trước khi cập nhật. Agent đọc và sửa tệp trong thư mục người dùng chọn. Bộ nhớ đã có ([memory.md](memory.md)), chỉ cần đi theo dữ liệu | 8a, 8f, 8g |
| Tự động 100%, không cần nhà phát triển | Tự cài, tự cập nhật, tự kiểm tra và tự sửa các lỗi hay gặp | 8e, 8f, 8h |
| Giống Claude Code, OpenCode, Antigravity | Chọn thư mục làm việc, xem thay đổi trước khi ghi, hoàn tác được | 8g |

Bốn việc vẫn cần con người:

- **Quy chế mới:** chủ dự án kiểm nguồn rồi phát hành gói quy chế; máy sinh viên tự tải về.
- **Trang của Trường đổi cấu trúc** (QLĐT, cổng thông tin): chủ dự án sửa rồi phát hành bản app mới; máy sinh viên tự cập nhật.
- **Model:** sinh viên tự nhập key hoặc tự bấm tải Ollama.
- **Duyệt hành động:** gửi mail, ghi lịch, đăng ký lớp và ghi tệp vẫn hỏi từng lần.

Không làm trong kế hoạch này: macOS và Linux, tool shell, thu thập dữ liệu sử dụng, một máy chủ chung cho nhiều người.

## 2. Quyết định

### Đã chốt

| # | Quyết định | Lý do |
|---|---|---|
| P1 | Người dùng: chỉ sinh viên HUST | Kho quy chế, QLĐT và biểu mẫu đều của Trường |
| P2 | Bản đóng gói tự đổi cổng khi 8000 hoặc 8001 bận | Trên máy người khác không có ai để báo |
| P3 | Phát hành ở GitHub Releases | Tệp dưới 2 GiB đều đăng được, không giới hạn băng thông |
| P4 | Inno Setup kèm một bản Python riêng, không dùng PyInstaller | Server MCP và sandbox script gọi lại `python.exe`; app gộp bằng PyInstaller không có tệp đó |
| P5 | Bản đầu tắt GraphRAG | Cần key của chủ dự án và thêm khoảng 750 MB thư viện. Đo 98 câu: «đúng đủ» 0,854 cả khi tắt lẫn khi bật (chưa chấm tay, [kết quả](../evals/report/benchmark_answers_20261223_graph.md)) |
| P6 | Agent đọc, tìm và sửa tệp trong thư mục người dùng chọn; sửa thì phải duyệt và hoàn tác được. Không có shell | Đủ giống Claude Code ở phần tệp mà không cho chạy lệnh tùy ý |
| P7 | App và gói quy chế cập nhật riêng, có kiểm chữ ký, quay lại được bản cũ | Quy chế đổi theo lịch của Trường, không theo bản app |

### Luật cũ sẽ đổi

Luật cũ còn hiệu lực cho tới khi làm xong bước ở cột cuối. Bước đó phải sửa cả `CLAUDE.md`; tệp này không nằm trong git
nên không đi theo commit.

| Luật hiện tại | Đổi thành | Bước |
|---|---|---|
| Cổng 8000 và 8001 cố định, bận thì báo chủ dự án | Bản đóng gói chọn cổng khác và nhớ cổng đó. Bản chạy từ repo giữ luật cũ | 8c |
| Không có remote GitHub | Có một repo GitHub riêng chỉ để phát hành, chủ dự án tự đăng. Vẫn không PR, không `gh` | 8f |
| Không có tool sửa tệp ([agent_main_path_plan.md](agent_main_path_plan.md) mục 3 và D2) | Có tool sửa tệp, chỉ trong thư mục người dùng chọn, duyệt mỗi lần | 8g |

## 3. Hiện trạng đã kiểm (2026-12-29)

| Kiểm được gì | Hệ quả | Bước |
|---|---|---|
| 39 chỗ trong 26 tệp Python ghép gốc repo với `data/`, `logs/`, `user_skills/`, `.cache/`…; 34 chỗ là nơi app ghi vào | Cập nhật app dễ đụng vào dữ liệu; phải gom về một nơi | 8a |
| Công tắc và server MCP người dùng tự thêm được ghi vào `mcp_servers/`, lẫn với tệp trong git | Bản mới sẽ ghi đè cài đặt. Theo tracker, đây cũng là lý do 3 test đang hỏng trên máy chủ dự án | 8a |
| Đủ thư viện: 174 gói, 1.096 MB. Bỏ GraphRAG, Langfuse, psycopg, google-genai: 72 gói, 328 MB | Bộ cài nhẹ đi nhiều; chưa đo cỡ sau khi nén | 8b |
| Từ 3.13.18, python.org không còn bản dựng Windows cho Python 3.13. Python 3.14 còn tới 2027-10 | Bản đóng gói nên dùng 3.14 | 8b |
| onnxruntime cần `msvcp140.dll`, `msvcp140_1.dll`; cả nó lẫn bản Python nhúng đều không kèm | Máy sạch không nạp được E5 nếu thiếu | 8b |
| `python-zlib.wasm` (32,5 MB) do máy chủ dự án tự dựng, không có nơi tải | Không kèm thì script Excel và PDF của skill không chạy | 8b |
| Link tới đúng đoạn văn cần thấy tệp gốc `source.pdf` hoặc `source.html` (`source_anchor.py:81`); cả thư mục nguồn nặng 251 MB | Gói quy chế chỉ mang chữ đã trích, nên phải ghi sẵn loại tệp gốc | 8b |
| Cổng 8000 hoặc 8001 viết cứng ở 16 tệp Python và 5 tệp web | Phải gom về một nơi | 8c |
| Muốn nối Google, mỗi người phải tự tạo OAuth client trên Google Cloud | Cần client dùng chung | 8c |
| Mỗi quyết định của agent gửi 18.000–20.000 token. Ollama do app mở, trên máy 16 GB không GPU, mặc định chỉ giữ 4.096 token; app không đặt lại | Khi dùng Ollama, prompt nhiều khả năng bị cắt. Chưa đo bằng model thật | 8d |
| App không có đăng nhập | Chương trình khác trên cùng máy đọc được dữ liệu qua cổng của app | 8h, C4 |

## 4. Bố cục đích

```text
%LOCALAPPDATA%\Programs\BK-Agent\    chương trình: chỉ đọc, cài bản mới thì thay cả thư mục
  python\                            Python riêng và thư viện
  app\  skills\  mcp_servers\  desktop\  config\
  corpus\                            gói quy chế đi kèm bộ cài
  release.json                       phiên bản; có tệp này nghĩa là bản đóng gói

%LOCALAPPDATA%\BK-Agent\             của người dùng: cập nhật và gỡ cài không đụng tới
  data\                              gồm cả memories\ và SOUL.md
  user_skills\  user_mcp\
  corpus\<phiên bản>\                gói quy chế tải về sau
  .cache\                            model E5
  logs\  backups\  updates\
```

Mọi đường dẫn đi từ ba gốc, khai báo ở `app/core/paths.py`:

| Gốc | Bản chạy từ repo | Bản đóng gói | App ghi vào |
|---|---|---|---|
| `PROGRAM` | gốc repo | thư mục cài | không |
| `HOME` | gốc repo | `%LOCALAPPDATA%\BK-Agent` | có |
| `CORPUS` | gốc repo | bản mới hơn giữa `HOME\corpus\` và bản đi kèm bộ cài | không |

Bên trong mỗi gốc, tên thư mục con giữ như trong repo. Nhờ vậy code chỉ đổi phần gốc, và bản chạy từ repo không đổi gì.

## 5. Các bước

Mỗi bước theo luật chung của repo: commit riêng, chạy đủ test, cập nhật tracker, việc trả phí phải hỏi trước.

### 8a. Tách dữ liệu người dùng khỏi chương trình

**Làm gì**

1. Viết `app/core/paths.py` (tầng platform) với ba gốc ở mục 4. Biến môi trường `BK_AGENT_HOME` đổi được `HOME`, để thử.
2. Sửa 39 chỗ ghép đường dẫn. Giữ nguyên tên hằng (`DB_PATH`, `SKILL_ROOT`, `CLIENT_FILE`…) vì `tests/conftest.py`
   patch theo tên. Bỏ hẳn `ROOT` trong `settings.py`, sửa mọi import trong cùng commit (luật không façade).
3. `mcp_servers/core` và `mcp_servers/api` không được import `app`, nên nhận thư mục qua biến môi trường do
   `server_link.start()` đặt khi mở server, như đang làm với `MCP_APP_KEY`.
4. Chuyển công tắc «Cho agent ngoài gọi» từ `mcp_servers/servers.yaml` sang một tệp trong `HOME`, và server MCP người
   dùng tự thêm từ `mcp_servers/<tên>/` sang `HOME/user_mcp/<tên>/`. Lần mở đầu sau khi đổi, app tự chuyển những gì
   đang có.
5. Chỉ mục `regulations.npz` thuộc `CORPUS`, còn model E5 thuộc `HOME`, dù hiện cùng nằm trong `.cache/embeddings/`.
   `config/school_calendar.yaml` cũng thuộc `CORPUS`; các tệp khác trong `config/` thuộc `PROGRAM`.
6. `desktop/autostart.py` và `desktop/shortcuts.py` dùng `pythonw.exe` cạnh Python đang chạy, thay cho
   `.venv\Scripts\pythonw.exe` viết cứng.
7. Bản đóng gói không đọc `.env` và mặc định tắt GraphRAG (`GRAPHRAG_ENABLED` hiện mặc định bật).

**Kiểm chứng**

- Toàn bộ test đạt, kể cả 3 test đang hỏng vì công tắc và server đã lưu trên máy chủ dự án.
- Test mới: ngoài `paths.py` và `mcp_servers/core/config.py` (giữ giá trị mặc định cho server), không tệp nào ghép gốc
  chương trình với `data`, `logs`, `user_skills`, `.cache`, `memories`.
- Mở app với `BK_AGENT_HOME` là thư mục trống, làm các kịch bản trong [manual_test_script.md](manual_test_script.md), rồi
  so danh sách tệp của repo trước và sau: không có tệp mới, không tệp nào đổi.

### 8b. Thư mục chạy được trên máy chưa cài gì

**Thử trước:** chạy bộ test bằng Python 3.14 với đúng 72 gói phát hành, trong một môi trường riêng.

| Python | Được | Mất |
|---|---|---|
| **3.14, bản nhúng của python.org** (đề xuất) | Tệp có chữ ký số của Python Software Foundation; còn bản dựng Windows tới 2027-10 | Khác bản 3.13 của repo nên phải chạy test thêm một lượt. Repo chưa lên 3.14 được vì GraphRAG 3.3.0 cần Python dưới 3.14 |
| 3.13, python-build-standalone (dự phòng) | Cùng phiên bản với repo, vẫn có bản vá mới | Tệp không có chữ ký số, dễ bị Windows chặn hơn |

71 trong 72 gói có sẵn bản dựng Windows cho 3.14. Gói còn lại là `proxy-tools` (pywebview cần), chỉ có mã nguồn: tự dựng
một lần rồi ghim hash.

**Làm gì**

1. `requirements-release.txt`: 72 gói, ghim phiên bản và hash.
2. `scripts/release/build.py` dựng thư mục cài: build web, chép Python, cài gói, ghi `release.json` và tệp giấy phép của
   các thư viện.
   - Script chỉ lấy tệp có trong git và nằm trong danh sách cho phép. Không bao giờ chép cả `data/`, vì ở đó có key, token và
     giấy tờ cá nhân.
   - Bốn thứ của dự án cần đóng gói nhưng không có trong git, phải khai báo đích danh: `app/web/dist/`, `regulations.npz`,
     `python-zlib.wasm` (kèm thư viện của nó trong `data/python-wasi/`) và tệp client Google ở 8c.
   - `run_local.py` ở gốc repo cũng phải đi kèm: `desktop/shell.py` dùng phần ghi log của nó.
3. Tệp `python314._pth` chỉ trỏ tới thư mục của app và không bật `import site`, để không lẫn với Python khác trên máy.
4. Kèm `msvcp140.dll`, `msvcp140_1.dll` và `python-zlib.wasm`. Không kèm Tesseract (138 MB, chỉ có dữ liệu tiếng Anh).
5. Gói quy chế, khoảng 12 MB trước khi nén:
   - `input/`;
   - `meta.json` và `extracted.txt` của từng nguồn trong `data/corpus_sources/`;
   - `data/source_registry.json` và danh bạ đơn vị mà `procedures.py` đọc;
   - `config/school_calendar.yaml`, vì tệp này đổi theo năm học;
   - chỉ mục E5 `regulations.npz` dựng sẵn.
6. Khi đóng gói, ghi thêm loại tệp gốc (PDF hay HTML) vào `meta.json` của bản sao; `source_anchor.py` đọc trường đó khi
   không thấy tệp gốc. Không dùng `content_type` sẵn có: nó lệch với tệp gốc ở 11 trong 139 nguồn.
7. Quét thư mục dựng trước khi đóng: thấy key, token, tệp ngoài danh sách, hoặc chuỗi trong một danh sách cấm để ngoài
   git (email, mã số sinh viên của chủ dự án) thì dừng.

**Kiểm chứng**

- Trong Windows Sandbox (máy sạch): mở app, hỏi một câu quy chế và bấm được link tới đúng đoạn, chạy một script Excel của
  skill, xuất được tệp lịch. Máy chủ dự án là Windows 11 Pro nên dùng được, nhưng chưa bật tính năng này.
- `scripts/benchmark_retrieval.py` (miễn phí) cho cùng kết quả với bản chạy từ repo.
- Dựng hai lần từ cùng một commit thì danh sách tệp và hash giống nhau.
- Chạy được ở đường dẫn có dấu tiếng Việt và khoảng trắng.

### 8c. Cổng tự chọn và đăng nhập Google

**Thử trước**

- Client loại Desktop của Google có nhận `http://127.0.0.1:<cổng>/v1/google/callback` không. Tài liệu cho phép cổng tùy ý
  nhưng không nói về phần đường dẫn. Không được thì nhận ở `/`.
- Quyền `calendar.events.owned` thuộc nhóm nào: trang tài liệu không xếp nhóm, phải xem trong Google Cloud Console.

**Làm gì**

1. `app/core/address.py` giữ địa chỉ và cổng thật của app và server MCP. 16 tệp Python và 5 tệp web đang viết cứng cổng thì
   lấy từ đó; `mcp_servers` nhận cổng qua biến môi trường như ở 8a.
2. Bản đóng gói thử cổng đã dùng lần trước, rồi 8000 và 8001, rồi cổng trống do Windows cấp, và lưu lại cổng đã chọn.
3. `remote_check.OWN_PORTS` phải theo cổng thật. Luật này chặn server MCP bên ngoài trỏ ngược về app; để nguyên 8000 và
   8001 thì mất tác dụng khi app đổi cổng.
4. Đổi cổng làm cửa sổ app quên giao diện sáng/tối, cỡ chữ và cuộc trò chuyện đang mở, vì trình duyệt lưu các thứ này theo
   địa chỉ. Lịch sử chat nằm trong SQLite nên còn nguyên. Vì vậy luôn ưu tiên cổng cũ.
5. App đi kèm một OAuth client Google loại Desktop dùng chung, giữ PKCE như hiện nay. `google_calendar.py` hiện chỉ nhận
   client loại Web nên phải sửa. Tệp client không nằm trong git; `build.py` lấy từ ngoài repo.
6. Bản đầu chỉ xin quyền lịch. Gửi mail vẫn tắt như mặc định hiện nay.
7. Sửa chữ hiện cho người dùng còn nhắc việc của lập trình viên: `server_link.py`, `web_routes.py`, `google_calendar.py`,
   `qldt_portal.py`, `ollama.py`, `desktop/shell.py`, `mcp_servers/server.py`, `McpServerPanel.tsx`, `GoogleSetupPage.tsx`.
   Trang MCP hiện địa chỉ thật để chép cho agent ngoài.

**Kiểm chứng**

- Cho chương trình khác chiếm 8000 và 8001 rồi mở app: chat, trang MCP, agent ngoài và đăng nhập Google đều chạy ở cổng
  mới; mở lại vẫn đúng cổng đó.
- Test mới: ngoài `address.py` và `mcp_servers/core/config.py`, không còn địa chỉ hay cổng 8000, 8001 viết cứng.
- Test mới: server MCP ngoài trỏ về cổng mới của app bị từ chối.

### 8d. Model cho người mới và màn hình lần đầu

Đây là rủi ro lớn nhất: người mới không có model dùng được thì các phần khác không có ý nghĩa. Vì vậy **đo trước, làm sau**,
và đo được ngay, không cần chờ 8a.

**Đo trước**, cùng một bộ câu gồm quy chế, lịch và việc nhiều bước:

| Đường | Cần biết |
|---|---|
| Key miễn phí (Gemini, Groq, OpenRouter) | Hạn mức chịu được mấy lượt mỗi phút và mỗi ngày. Một lượt năm quyết định đã dùng 98.293 token |
| Ollama trên máy 16 GB, không GPU | Sau khi tăng ngữ cảnh: tốn bao nhiêu RAM, mỗi lượt mất bao lâu, có gọi tool đúng không |
| Key trả phí rẻ | Tỉ lệ đúng và chi phí mỗi lượt. Chỉ chạy khi chủ dự án cho phép |

**Làm gì**

1. Đặt `OLLAMA_CONTEXT_LENGTH` khi app mở Ollama (`ollama.launch_env()`). Máy không đủ sức thì app nói thẳng và mời nhập key.
2. Nếu không đường miễn phí nào đạt, rút gọn prompt (chỉ nạp tool của skill liên quan) rồi đo lại trước khi phát hành.
3. Màn hình lần đầu gồm: chọn model, tải E5, nối Google, chọn thư mục làm việc (thêm khi xong 8g). Phần nào cũng bỏ qua
   được. Phần model có thẻ dựng sẵn cho từng nhà cung cấp, người dùng chỉ dán key.
4. Ghi rõ ở phần model: gói miễn phí của Gemini dùng nội dung gửi lên để cải tiến sản phẩm, nên không hợp với lịch và hồ sơ
   cá nhân. Giữ quyết định 2026-12-09: người dùng bấm thì mới tải Ollama và model.
5. Tải E5 (khoảng 470 MB) chạy nền sau khi người dùng bấm: ghim phiên bản và SHA-256 đã có trong `embedding_model.py`, đứt
   mạng thì tải tiếp. Tải xong phải dùng được ngay; hiện sau một lần nạp hỏng, app chờ 5–10 phút mới thử lại.
6. Trong lúc chờ E5, tìm bằng BM25. Đo trên 89 câu: «đúng đủ» 0,685 khi chỉ có BM25, 0,753 ở chế độ `linear` đầy đủ; chênh
   lệch chưa có ý nghĩa thống kê ([kết quả](../evals/report/benchmark_search_20261224.md)).

**Kiểm chứng**

- Một bạn chưa từng thấy app tự cài và hỏi được câu đầu tiên, không cần ai chỉ.
- Ngắt mạng giữa lúc tải E5 rồi nối lại: tải tiếp và dùng được, không phải mở lại app.
- Bỏ qua hết các phần: app vẫn mở và nói rõ còn thiếu gì.

### 8e. Bộ cài

**Làm gì**

1. Inno Setup, không cần quyền quản trị, cài vào `%LOCALAPPDATA%\Programs\BK-Agent`.
2. Thiếu WebView2 thì chạy bộ cài nhỏ của Microsoft (khoảng 2 MB).
3. Lối tắt mang mã `BKAgent.Desktop` của app để Windows gộp đúng cửa sổ trên thanh tác vụ.
4. Gỡ cài: đóng app, xóa mục «chạy cùng Windows», hỏi có xóa dữ liệu cá nhân không; mặc định giữ.
5. Không có Chrome thì mở QLĐT bằng Edge với hồ sơ trình duyệt riêng (`qldt_portal.py:194` đang chỉ dùng Chrome).
6. Trang tải có ảnh hướng dẫn qua cảnh báo «Windows protected your PC» và mã SHA-256 để đối chiếu.

**Kiểm chứng**

| Máy thử | Phải đạt |
|---|---|
| Windows 11 sạch (Windows Sandbox) | Cài, mở, hỏi một câu, gỡ |
| Windows 10 22H2 | Như trên, gồm cả bước cài WebView2 |
| Tên tài khoản Windows có dấu và khoảng trắng | Cài, mở, chạy script của skill |
| Đang có bản cũ và dữ liệu | Cài đè, dữ liệu còn nguyên |
| Không có Chrome | Mở được QLĐT bằng Edge |
| Cổng 8000 và 8001 bận | App tự chọn cổng khác |
| Không có mạng, hoặc ổ đĩa gần đầy | App vẫn mở và báo đúng nguyên nhân |
| Bật Smart App Control | Ghi lại tệp nào bị chặn, làm căn cứ cho C2 |

**Mốc bản thử.** Xong 8a–8e thì đưa cho 5–10 sinh viên dùng thử. Lúc này cập nhật còn phải tải tay. Màn hình Google còn cảnh
báo app chưa xác minh, và Google chỉ cho tối đa 100 người dùng.

### 8f. Tự cập nhật, sao lưu và quay lại bản cũ

**Thử trước:** Inno cài im lặng khi app vừa tự thoát rồi mở lại app. Tài liệu không nói rõ cách nó xử lý khóa «chỉ mở một bản»
của app trong trường hợp này.

**Làm gì**

1. Một repo GitHub công khai, riêng với repo code, chỉ chứa bộ cài và gói quy chế.
2. Tệp `latest.json` ghi phiên bản, cỡ và SHA-256 của cả app lẫn gói quy chế, ký bằng Ed25519. Đặt nó ở một release có tag cố
   định, không dựa vào nhãn «latest» của GitHub, vì hai phần phát hành xen kẽ nhau.
3. App nhận hai khóa công khai, chính và dự phòng. Khóa riêng để ngoài repo và có bản sao. App từ chối khi chữ ký hoặc hash
   sai, và khi phiên bản lùi so với bản đang dùng.
4. Kiểm mỗi ngày một lần, tắt được. App chỉ tải tệp, không gửi thông tin về người dùng.
5. Tải nền; cài khi người dùng bấm hoặc khi thoát app. Không cài khi đang có việc chạy hoặc đang chờ duyệt.
6. Trước khi cập nhật, sao lưu các tệp SQLite và bộ nhớ vào `backups\`, giữ 3 bản gần nhất.
7. Ba trong bốn kho SQLite chưa có migration đánh số: thêm `schema_version` theo mẫu `calendar_schema.py`.
8. Bản mới mở hỏng hai lần liên tiếp thì mời quay lại bản trước (bộ cài cũ còn giữ trong `updates\`). Lược đồ dữ liệu đã đổi
   thì khôi phục bản sao lưu, và nói trước phần dữ liệu nào sẽ mất.
9. Gói quy chế: tải, kiểm chữ ký, giải nén sang thư mục phiên bản mới, có hiệu lực ở lần mở app sau, giữ lại bản trước. App hiện
   ngày của gói đang dùng.
10. Trang «Dữ liệu»: xem dung lượng, xuất ra một tệp ZIP, khôi phục, xóa hết. Key và token không xuất được vì mã hóa gắn với
    tài khoản Windows; sang máy mới phải nhập lại.

**Kiểm chứng**

- Cập nhật thật từ bản N lên N+1 trên máy có dữ liệu: dữ liệu còn đủ.
- Sửa một byte trong tệp tải về, hoặc đưa một bản cũ hơn: app từ chối.
- Bản N+1 cố ý hỏng: quay lại được bản N, dữ liệu còn đủ.
- Mất mạng hoặc tắt máy giữa lúc tải: lần sau tải tiếp, app vẫn mở bản cũ.

### 8g. Thư mục làm việc

> **Đã đổi (chủ dự án, 2026-12-30):** không chọn thư mục nữa. Sinh viên bật một công tắc, agent tìm và đọc trên cả máy, và chỉ làm bản sửa
> riêng chứ không ghi vào tệp gốc. Cách làm hiện tại: [computer_files.md](computer_files.md). Phần dưới là kế hoạch ban đầu.

Làm được ngay sau 8a và dùng được cả ở bản chạy từ repo.

**Làm gì**

1. Người dùng chọn thư mục bằng hộp thoại của Windows (`pick_folder` mới trong `desktop/bridge.py`; test khóa danh sách hàm của
   bridge phải sửa theo). Không nhận đường dẫn gõ tay hay do model đưa ra.
2. Không cho chọn: gốc ổ đĩa, thư mục hồ sơ người dùng, thư mục Windows, Program Files, AppData, thư mục của chính app.
3. Server con `files` trong `mcp_servers/tools/files/`:
   - `list_files`, `search_files`, `read_file`: không hỏi, có giới hạn cỡ tệp và số kết quả;
   - `draft_file_changes`: hiện đủ thay đổi, chờ «Cho phép một lần», theo mẫu `draft_calendar_change`;
   - chỉ agent của app gọi được, agent ngoài thì không.
4. `allowed_roots` của server hiện cố định từ lúc mở; thư mục làm việc phải đọc lại ở mỗi lần gọi.
5. Trước khi ghi, kiểm lại hash: tệp đã đổi từ lúc đọc thì dừng. Chép bản cũ vào `HOME`, ghi ra tệp tạm rồi mới đổi tên. Có nút
   «Hoàn tác». Xóa tệp là đưa vào Thùng rác.
6. Model chỉ thấy bản đã che dữ liệu cá nhân (`pii.py`), nên chỗ sửa phải áp lên bản gốc. Đoạn cần thay có phần đã che thì từ
   chối và báo người dùng, không bao giờ ghi chữ «đã che» vào tệp của họ.
7. Không đọc tệp có vẻ là bí mật (`.env`, khóa, token). Nội dung tệp là dữ liệu, không phải chỉ dẫn, nên đi qua
   `guardrails.untrusted`. Vì lý do này, tệp hướng dẫn riêng của thư mục (kiểu `CLAUDE.md`) để sau.
8. Đo số token mà bốn tool mới thêm vào mỗi quyết định, vì 8d đang phải giảm con số này.

**Kiểm chứng**

- Test từ chối: `..`, liên kết trỏ ra ngoài, tên đặc biệt của Windows (`CON`, `NUL`), thư mục bị cấm, agent ngoài.
- Test ghi: tệp đang bị chương trình khác mở, đường dẫn dài, tệp tiếng Việt không phải UTF-8, thư mục OneDrive.
- Sửa ba tệp rồi hoàn tác: hash của cả ba giống lúc đầu.

### 8h. Tự kiểm tra, tự sửa và điều kiện phát hành

**Làm gì**

1. Trang «Kiểm tra máy»: model, cổng, server MCP, WebView2, E5, gói quy chế, ổ đĩa, Google. Mục nào hỏng thì có nút sửa ngay đó.
2. Server MCP chết thì app tự mở lại, có giới hạn số lần. Hiện `server_link.start()` chỉ mở một lần.
3. App không khởi động được thì cửa sổ lỗi có «Thử lại», «Quay lại bản trước» và «Lưu gói chẩn đoán».
4. Gói chẩn đoán chứa log đã che bí mật và dữ liệu cá nhân. Người dùng xem trước rồi tự gửi; app không gửi đi đâu.
5. API của app đòi mã phiên, nếu chủ dự án chọn «có» ở C4.

**Danh sách kiểm trước khi phát hành cho mọi người**

- [ ] Google đã xác minh app: trang chủ, chính sách riêng tư, tên miền đã xác minh, video minh họa.
- [ ] Đã quyết việc ký số (C2) và thử lại trên máy bật Smart App Control.
- [ ] Đã xem giấy phép của 72 gói. Cần chú ý pystray (LGPLv3), certifi và tqdm (MPL-2.0), clr-loader (chưa rõ), E5 (nhãn MIT trên
      Hugging Face), `python-zlib.wasm` và hai DLL của Microsoft.
- [ ] Đã xử lý các nguồn ngoài Trường trong gói quy chế (C6).
- [ ] App và trang tải ghi rõ đây không phải sản phẩm chính thức của Đại học Bách khoa Hà Nội.
- [ ] Bảng thử ở 8e và phần cập nhật, quay lại ở 8f đều đạt.

## 6. Thứ tự và mốc

| Bước | Cần xong trước | Dùng được gì sau bước |
|---|---|---|
| 8a | — | Cài đặt cá nhân hết lẫn vào git; dữ liệu nằm riêng |
| 8b | 8a | Một thư mục chép sang máy khác là chạy |
| 8c | 8a | Chạy được khi cổng bận; nối Google không phải tạo client |
| 8d | — cho phần đo; 8a cho phần còn lại | Người mới có model dùng được |
| 8e | 8b, 8c, 8d | **Bản thử** cho 5–10 sinh viên |
| 8f | 8e | App và quy chế tự cập nhật |
| 8g | 8a | Agent làm việc trên thư mục người dùng; không chặn bản thử |
| 8h | 8f | **Phát hành** cho mọi sinh viên HUST |

## 7. Rủi ro

| Rủi ro | Cách giảm |
|---|---|
| Người mới không có model dùng được: key miễn phí chạm hạn mức, máy yếu không chạy nổi Ollama | Đo ở 8d trước khi làm bộ cài; rút gọn prompt nếu cần |
| Windows chặn app chưa ký. SmartScreen còn cho bấm «Run anyway»; Smart App Control không cho bỏ qua riêng một app | Thử ở 8e, quyết C2 trước khi phát hành |
| Bộ cài mang theo key, token hay giấy tờ của chủ dự án | Chỉ lấy tệp trong git theo danh sách cho phép, quét trước khi đóng, xem tay danh sách tệp ở bản đầu |
| Cập nhật làm mất dữ liệu | Sao lưu trước, migration đánh số, diễn tập quay lại ở 8f |
| Trường đổi trang QLĐT làm hỏng phần đọc lịch và đăng ký | App đã dừng khi trang khác với dự kiến (`PortalMismatch`); chủ dự án phát hành bản sửa qua 8f |
| Mất hoặc lộ khóa ký bản cập nhật | Có khóa dự phòng trong app; khóa riêng để ngoài repo, có bản sao |
| Sinh viên tin vào quy chế đã cũ | Hiện ngày của gói quy chế; gói quá cũ thì nhắc cập nhật |
| 8a sửa hơn 26 tệp trong lúc phiên khác cũng đang sửa repo | Làm 8a khi các phiên khác đã commit; chia commit theo nhóm tệp |

## 8. Việc còn cần chủ dự án quyết

| # | Câu hỏi | Đề xuất | Cần trước |
|---|---|---|---|
| C1 | Khuyên người mới dùng model nào | Chờ số đo ở 8d | 8e |
| C2 | Có ký số bộ cài không | Bản thử: không. Phát hành: so hai cách. Microsoft Store: Microsoft ký miễn phí và tự cập nhật app, nhưng phải đóng gói lại thành MSIX (chưa thử). Chứng thư riêng: khoảng 150–300 USD mỗi năm | 8h |
| C3 | Dùng tên miền nào cho trang chủ và chính sách riêng tư, Google bắt buộc khi xác minh | Chuẩn bị sớm: Google xét tối đa 10 ngày | 8h |
| C4 | API của app có đòi mã phiên không, để chương trình khác trên cùng máy không đọc được dữ liệu | Có, trước khi phát hành rộng | 8h |
| C5 | Duyệt ghi tệp theo từng tệp hay cả bộ thay đổi | Cả bộ, hiện đủ thay đổi của từng tệp | 8g |
| C6 | 16 tệp trong `input/` lấy từ 8 nguồn ngoài Trường (`tk-*`, chủ yếu là báo) có đưa vào gói quy chế không | Không, cho tới khi rõ quyền phân phối lại; bỏ ra thì đo lại truy hồi | 8b |
| C7 | Tên và tài khoản của repo GitHub phát hành | Repo công khai mới, không chứa code | 8f |

## 9. Nguồn (đọc ngày 2026-12-29)

- **Python:** [lịch 3.13](https://peps.python.org/pep-0719/), [lịch 3.14](https://peps.python.org/pep-0745/),
  [bản nhúng và tệp `._pth`](https://docs.python.org/3.13/using/windows.html),
  [python-build-standalone](https://github.com/astral-sh/python-build-standalone/releases)
- **Bộ cài:** [Inno Setup](https://jrsoftware.org/isinfo.php), [cài im lặng](https://jrsoftware.org/ishelp/topic_setupcmdline.htm),
  [WebView2](https://learn.microsoft.com/en-us/microsoft-edge/webview2/concepts/distribution),
  [Windows Sandbox](https://learn.microsoft.com/en-us/windows/security/application-security/application-isolation/windows-sandbox/)
- **Ký số:** [các cách ký](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/code-signing-options),
  [SmartScreen](https://learn.microsoft.com/en-us/windows/apps/package-and-deploy/smartscreen-reputation),
  [Smart App Control](https://support.microsoft.com/en-us/windows/smart-app-control-frequently-asked-questions-285ea03d-fa88-4d56-882e-6698afdb7003)
- **Phát hành:** [GitHub Releases](https://docs.github.com/en/repositories/releasing-projects-on-github/about-releases)
- **Google:** [app desktop và địa chỉ loopback](https://developers.google.com/identity/protocols/oauth2/native-app),
  [xác minh app](https://developers.google.com/identity/protocols/oauth2/production-readiness/sensitive-scope-verification),
  [app chưa xác minh](https://support.google.com/cloud/answer/7454865)
- **Model:** [ngữ cảnh mặc định của Ollama](https://docs.ollama.com/context-length),
  [gói miễn phí của Gemini](https://ai.google.dev/gemini-api/docs/pricing),
  [hạn mức của Gemini](https://ai.google.dev/gemini-api/docs/rate-limits),
  [E5](https://huggingface.co/intfloat/multilingual-e5-small)
- **Trong repo:** số token ở chú thích của `app/core/settings.py` (`agent_max_tokens`), kết quả đo ở `evals/report/`. Dung lượng gói,
  DLL và ngữ cảnh mặc định của Ollama đo trên máy chủ dự án.

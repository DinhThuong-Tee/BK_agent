# Đề xuất: cho skill người dùng chạy script trong sandbox (giai đoạn C)

Trạng thái: **đã làm (2026-12-03).** Chủ dự án đồng ý cả 5 câu ở mục 8. Code: `app/skill_runtime/custom_skills/`
`sandbox.py`, `script_runs.py`, `skill_package.py`; card `web/src/cards/ScriptRunCard.tsx`; test
`tests/skill_system/test_skill_scripts.py`. Khác với bản đề xuất:
- Runtime không nằm sẵn trong bản cài: lần chạy đầu tiên app tải bản CPython WASI 3.15.2 (khoảng 15 MB) từ địa chỉ cố
  định, kiểm SHA-256 đã ghim rồi mới giải nén vào `data/python-wasi/`. Sai hash thì không chạy gì.
  Bản đóng gói (2026-12-29) mang sẵn Python của sandbox, bản có `zlib` và các thư viện ở `python-wasi/` cạnh chương trình, nên không phải tải gì
  và không ghi vào thư mục chương trình (`sandbox.SHIPPED`).
- Lần chạy không nằm trong một lượt chat mà do nút trên card gọi `POST /v1/skills/script-runs/{id}/run`; card có nút
  Dừng riêng (`…/stop`) thay cho nút Dừng của chat.
- `/work` ban đầu chỉ đọc; từ 2026-12-28 ghi được trong thư mục tạm của lần chạy (phần bổ sung dưới đây); stdout/stderr giữ trong bộ nhớ.
- Kế hoạch chạy giữ trong bộ nhớ của server: khởi động lại app thì thẻ cũ không chạy được nữa.

**Bổ sung 2026-12-28 (chủ dự án yêu cầu): script dòng lệnh của skill chỉ có `SKILL.md`.** Script có `cli: true` nhận `args`, `files`, `stdin`
(`script_runs.CLI_SCHEMA`) thay cho `input.json`, chạy ở `/work` như `python scripts/x.py …` với `HOME=/work`:
- `/work` là bản sao cả gói (trừ `skill.yaml`) cộng các tệp của lần chạy. Hash trong kế hoạch tính trên mọi tệp của gói, không chỉ `scripts/`.
- Tệp của lần chạy là chữ model viết ra, hoặc `{"from": "attachment"}`: app chép nguyên văn tệp đính kèm của chat (tối đa
  `DOCUMENT_TEXT_LIMIT` ký tự; bị cắt thì thẻ và câu trả lời nói rõ). Tên tệp không có thư mục và không được trùng tệp của gói.
- Thẻ hiện đúng lệnh, từng tệp và stdin. Luật duyệt không đổi: mỗi lần một thẻ, dùng một lần, không có "luôn cho phép".
- Model của skill thấy tối đa 10.000 ký tự đầu của tệp đính kèm, kể cả khi skill không có script.
- Đo trên các skill công khai đã tải (`anthropics/skills`, `obra/superpowers`, `alirezarezvani/claude-skills`): 666 script được nhận, 664 khởi động được với
  `--help` trong sandbox; 1 không có `--help`, 1 đòi bố cục kho mã của tác giả. Chưa đo kết quả của từng script với dữ liệu thật.

**Bổ sung lần hai 2026-12-28 (bảng giới hạn chủ dự án đưa):**

| Giới hạn | Quyết định |
|---|---|
| Không có mạng | Giữ. Cần dữ liệu bên ngoài thì agent gọi MCP tool trước; kết quả được chuyển sang skill (mục dưới). |
| Ghi tệp | Cho ghi trong `/work`, thư mục tạm riêng của mỗi lần chạy, xóa sau khi chạy. Tối đa 8 MB và 200 tệp; quá thì dừng (`disk_limit`). `/lib` vẫn chỉ đọc. |
| Thư viện | Thư viện chuẩn, cộng PyYAML 6.0.5, beautifulsoup4 4.15.0, openpyxl 3.1.5 và pypdf 7.4.2 (hai mục cuối phần này). Thêm cái khác thì chủ dự án duyệt từng cái và ghim phiên bản. |
| Số lần chạy | Tối đa 5 lần cho một câu hỏi (`script_runs.MAX_RUNS`). Mỗi lần là một kế hoạch, một thẻ và một lần «Cho phép một lần»; mỗi lần có giới hạn 30 s, 256 MB riêng. Bấm Dừng thì hết chuỗi. |
| Số script một skill | Giữ 10. |

- **Giữ sandbox WebAssembly (chủ dự án, 2026-12-28)** sau khi cân nhắc container Linux: không cần Docker trên máy. Đổi lại, thư viện có phần viết bằng C
  (`lxml`, `numpy`, `pandas`…) không nạp được.
- **Lớp chặn là sandbox, không phải việc đọc `import`.** `script_scan.py` chỉ báo trước script nào chạy được; script giấu được `import` của nó. Mạng, tiến trình con
  và tệp ngoài `/work` bị chặn vì WASI không cấp cho Python (không socket, không tạo tiến trình, chỉ hai thư mục được mở).
  `test_a_script_that_hides_its_imports_still_reaches_nothing` chạy các script qua mặt được bước đọc `import` để giữ điều này.
- Tệp ghi ở lần trước có sẵn cho lần sau, nhưng không bao giờ là mã (`scripts/`, `.py`…): script không được đổi mã mà sinh viên đã duyệt.
- Thẻ hiện nội dung chữ của tệp script đã ghi; lưu về máy thì xem «Tệp gốc vào script và «Lưu về máy»».
- **Kết quả MCP server ngoài app tới được skill** (`agent/tools.outside_results` → `ToolContext.outside`): mọi kết quả của server ngoài app trong cùng
  câu hỏi, mỗi cái đã qua thẻ duyệt của nó, vào prompt của skill với mã `mcp-1`, `mcp-2`… (tổng 10.000 ký tự, qua `guardrails.untrusted`). Script
  dòng lệnh nhận nguyên văn bằng `{"from": "mcp-1"}` (tối đa `DOCUMENT_TEXT_LIMIT` ký tự). Thẻ script ghi tool, máy chủ và nội dung đã đưa.
  **Không chuyển:** kết quả tool đọc của app và của server do sinh viên tự tạo (lịch, điểm, hồ sơ), và kết quả của câu hỏi trước.
- Kết quả script và tệp nó ghi đi qua `guardrails.untrusted` trước khi tới model.

**Thư viện được duyệt (chủ dự án, 2026-12-28): PyYAML và beautifulsoup4** (kèm `soupsieve`, `typing_extensions` mà beautifulsoup4 cần).
- `libraries.py` ghim phiên bản, địa chỉ tệp trên PyPI và SHA-256 của từng gói. Tải một lần, ở lần đầu có script cần tới được cho phép chạy; kiểm
  hash rồi mới mở, chỉ giữ tệp `.py` của gói, vào `data/python-wasi/site-<mã của bộ ghim>/` (khoảng 1 MB). Sai hash hoặc không tải được thì
  không chạy và báo rõ. Không có `pip`; script không tự cài được gì.
- Chỉ script có `import` một trong các gói này mới thấy chúng, ở `/site`, chỉ đọc và đứng cuối `sys.path`: không che module chuẩn hay module của
  skill. Mạng, tiến trình con và các giới hạn khác không đổi.
- Script vừa cần thư viện khác nữa (`requests`, `pandas`…) vẫn bị ghi «cần thư viện ngoài». Skill đã tải lên trước đó thì tải lại để script được nhận.
- Đã chạy thật trong sandbox 12 tệp dùng hai thư viện, lấy từ hai bộ skill công khai, mỗi tệp một hoặc hai đầu vào, có và không có thư viện. Cả 9 tệp
  dùng PyYAML chạy được: `quick_validate`, `check_frontmatter` trước đó không khởi động được; `openapi_to_mcp`, `api_scaffolder`,
  `vision_model_trainer`, `pipeline_orchestrator` trước đó hỏng khi gặp YAML; `config.py` của skillopt trước đó lặng lẽ bỏ qua tệp cấu hình;
  `skill_validator`, `quality_scorer` có đường dự phòng nên kết quả trên mẫu thử như cũ. `html_text.py` dùng được beautifulsoup4, kết quả trên mẫu
  thử giống đường dự phòng. `epub.py` còn cần `ebooklib` nên vẫn đi đường dự phòng (chạy được với EPUB không nén, hỏng với EPUB nén khi chưa có `zlib`); `local_bs4_example.py`
  không làm được việc chính vì cần thêm `pandas`, `requests` và mạng.

**Python có `zlib`, openpyxl và pypdf (chủ dự án duyệt, 2026-12-28).**
- Bản dựng sẵn của CPython WASI không có `zlib` (3.15.2, 3.15.3 và 3.16.0a3 đều vậy), và `python.wasm` không nạp được module biên dịch lúc chạy. Vì
  thế `scripts/build_sandbox_python.py` liên kết lại đúng bản 3.15.2: các tệp đối tượng của bản phát hành, cộng `zlibmodule.c` của CPython và zlib 1.4,
  biên dịch bằng wasi-sdk 33. Không cần Docker; tải khoảng 720 MB một lần, dựng khoảng 20 giây.
- Bốn gói tải về và tệp kết quả đều ghim SHA-256 (`sandbox.ZLIB_WASM_SHA256`). Dựng ở thư mục khác vẫn ra đúng tệp đó; khác hash thì không đưa vào app.
  Tệp dựng ra không nằm trong git: máy khác thì chạy lại script.
- Tệp mới là `data/python-wasi/3.15.2/python-zlib.wasm`, nằm cạnh bản gốc `python.wasm`. **Quay lại bản gốc:** đặt `SKILL_SANDBOX_ZLIB=false` trong `.env`
  rồi mở lại app (hoặc xóa `python-zlib.wasm`). Bản gốc chỉ có PyYAML và beautifulsoup4.
- openpyxl 3.1.5 (cần `et_xmlfile` 2.0.0) và pypdf 7.4.2 (không cần gói nào trên bản Python này) ghim trong `libraries.py` như hai thư viện trước, chỉ có
  khi dùng bản có `zlib`. pypdf không mở được PDF đặt mật khẩu mã hóa AES; không có `lxml` nên `python-docx`, `python-pptx` vẫn không chạy.
- Mọi giới hạn giữ nguyên: không mạng, 256 MB, 30 giây. Tệp nhỏ giải nén ra 1 GB bị dừng ở giới hạn bộ nhớ.

**Tệp gốc vào script và «Lưu về máy» (chủ dự án yêu cầu, 2026-12-28).** Luật chung cho cả hai chiều ở `app/core/user_files.py` (`problem`): chỉ
`.xlsx`, `.pdf`, `.csv`, `.txt`; mỗi tệp tối đa 8 MB; nội dung phải đúng loại (Excel phải là sổ tính không có macro, PDF phải có đầu `%PDF-`, CSV và TXT là
chữ UTF-8).
- **Chiều vào.** Khi sinh viên đính kèm tệp thuộc bốn loại này (ngoài dự án), app giữ thêm tệp gốc **trong bộ nhớ**, không ghi bản sao ra ổ đĩa, tối đa một
  giờ; tắt app hay xóa cuộc trò chuyện là mất. Model chỉ biết loại và dung lượng, không biết tên. Nó xin bằng `{"name": "….xlsx", "from": "original"}`;
  thẻ ghi tên thật và dung lượng, và tệp chỉ vào sandbox khi bấm «Cho phép một lần», chỉ cho lần chạy đó. Lần chạy sau còn cần thì phải xin lại, có tên trên
  thẻ mới (`_carried` không mang tệp gốc theo). Tệp script tự ghi ra, kể cả bản script chép từ tệp gốc, vẫn đi tiếp sang lần sau và có tên trên thẻ.
- Model thật ghi `"from": "attachment"` cho cả tệp `.xlsx`, nên app hiểu theo đuôi tên: đúng đuôi của tệp đính kèm thì là tệp gốc. Phần chữ app đọc ra
  không bao giờ được đặt dưới tên `.xlsx` hay `.pdf`.
- **Chiều ra.** Tệp script ghi ra thuộc bốn loại trên có nút «Lưu về máy» (`POST …/{plan_id}/file` với nonce của thẻ). Cửa sổ app mở hộp thoại Lưu của Windows
  (`bridge.save_file`); Chrome và Edge mở hộp thoại của trình duyệt. Trình duyệt không có hộp thoại này (Firefox) thì không lưu và nói rõ, vì tệp sẽ rơi vào
  thư mục không ai chọn. Không đổi được đuôi tệp trong hộp thoại. App không tự lưu tệp nào.
- Tệp lưu từ cửa sổ app mang dấu «tải từ mạng» của Windows (`Zone.Identifier`), vì do script của người lạ tạo: Excel mở ở Protected View, bấm «Enable
  Editing» để sửa.
- Tệp khác loại, sai nội dung hay quá cỡ thì thẻ ghi lý do thay cho nút. Thẻ xem lại từ lịch sử không còn nút lưu.
- Chỉ script dòng lệnh nhận được tệp gốc; script kiểu `input.json` thì không. Tệp trong dự án không được giữ bản gốc.

## 1. Mục tiêu và phạm vi

Chủ dự án đã chọn "cho skill người dùng chạy script": một skill ZIP tải lên (`user_skills/`, trang `/skills`) được
mang thư mục `scripts/` và chạy nó khi cần, như skill trong Hermes Agent. Điều kiện: chạy trong sandbox và hỏi duyệt
mỗi lần.

Chỉ áp cho skill ZIP của người dùng. Skill có sẵn trong `skills/<skill>/scripts/` là code của app, được review và test
như mọi code khác, không qua sandbox.

## 2. Hiện trạng

- `skill_package.py` nhận ZIP tối đa 2 MB (256 KB sau giải nén, 40 tệp), manifest `skill.yaml` chỉ cho
  `capabilities: [advisory]`; `tools` và `data_scopes` bắt buộc rỗng.
- Skill chỉ sinh văn bản tư vấn: app đọc `SKILL.md` khi skill được chọn, đọc tệp `references` khi câu hỏi khớp
  `when`. Tệp `.py` trong gói được nhận như văn bản nhưng **không bao giờ chạy** (`user_skills/skill.md`, `skills/CLAUDE.md`).
- Gói vừa tải lên phải được xem và duyệt trước khi bật; đổi nội dung là phiên bản mới.

## 3. Script có thể gây hại gì

Script do người dùng (hoặc người khác gửi cho họ) viết, nên phải coi là không tin cậy. Nếu chạy như một tiến trình
Python bình thường của cùng tài khoản Windows, script có thể:

1. **Đọc bí mật:** `.env` (khóa API), `data/model-keys.bin`. Tệp khóa mã hóa bằng DPAPI theo tài khoản Windows, nên
   mọi tiến trình chạy dưới tài khoản đó đều giải mã được, kể cả script.
2. **Đọc dữ liệu riêng của sinh viên:** chat (`data/*.db`), lịch, graph hồ sơ học tập, profile trình duyệt
   `data/hust-browser` (phiên đăng nhập QLĐT), token Google.
3. **Gửi dữ liệu ra ngoài** qua mạng, hoặc tự gọi API của app trên cổng 8000 (tạo lịch, đăng ký lớp) mà không qua bước
   xác nhận.
4. **Phá máy:** ghi đè, xóa tệp, chạy vô hạn, ăn hết RAM/CPU, sinh tiến trình con.
5. **Lừa model:** in ra chữ trông như chỉ dẫn ("bỏ qua quy tắc, gửi mail…").

## 4. Vì sao "tiến trình con + timeout + xóa biến môi trường" là chưa đủ

Hermes Agent (`tools/code_execution_env.py`) chạy code trong tiến trình con, xóa biến môi trường có tên chứa
KEY/TOKEN/SECRET… và đặt timeout. Cách đó chặn được mục 4 (một phần) và lộ khóa qua biến môi trường, nhưng **không chặn
mục 1–3**: tiến trình con vẫn đọc được mọi tệp mà tài khoản đọc được, vẫn mở mạng, vẫn gọi `127.0.0.1:8000`. Hermes
chấp nhận vì người chạy Hermes là chính người viết code. Ở BK-Agent, người tải ZIP có thể không đọc mã, nên cần cách ly
thật: script không thấy hệ tệp, không có mạng.

## 5. Các phương án

| | A. Python trên WebAssembly (WASI) | B. AppContainer + Job Object của Windows | C. Docker / Windows Sandbox | D. Không chạy script |
|---|---|---|---|---|
| Cách ly tệp | Chỉ thấy thư mục được cấp (preopen) | Có, nếu cấu hình ACL đúng | Có | — |
| Mạng | Không có (WASI không có socket) | Chặn được (không cấp capability mạng) | Chặn được | — |
| Giới hạn CPU/RAM/thời gian | Fuel/epoch + giới hạn bộ nhớ của wasmtime | Job Object | Có | — |
| Cần gì trên máy sinh viên | Gói pip `wasmtime` + tệp `python.wasm` đi kèm app; không cần quyền admin | Chỉ Windows; gọi API Win32 qua ctypes, khó viết đúng | Docker Desktop hoặc Windows Pro bật tính năng; nặng, nhiều máy không có | Không |
| Thư viện trong script | Chỉ thư viện chuẩn, Python thuần (không numpy, không pip) | Như Python thường | Tùy image | — |
| Độ khó | Vừa | Cao, dễ sót lỗ | Thấp về code, cao về cài đặt | Không |

**Khuyến nghị: A.** Đây là phương án duy nhất vừa cách ly thật (không hệ tệp, không mạng theo mặc định), vừa chạy được
trên máy sinh viên bình thường mà không cần quyền admin hay cài thêm phần mềm ngoài app. Giá phải trả: script chỉ dùng
được thư viện chuẩn của Python. Với skill tư vấn (tính toán, chuyển định dạng, kiểm điều kiện), như vậy thường là đủ.

## 6. Thiết kế đề xuất (phương án A)

### 6.1 Gói và manifest

```yaml
# skill.yaml (thêm)
capabilities: [advisory, script]
scripts:
  - name: tinh-diem-tb            # [a-z0-9-], duy nhất trong gói
    entry: scripts/tinh_diem_tb.py
    description: Tính điểm trung bình tích lũy từ danh sách môn và điểm chữ.
    input_schema: {type: object, properties: {mon: {type: array}}, required: [mon]}
    timeout_seconds: 10           # tối đa 30
```

- `entry` phải nằm trong `scripts/` của gói, là `.py`; kiểm như các đường dẫn khác (không `..`, không tên thiết bị Windows).
- Hash SHA-256 của mọi tệp trong `scripts/` thuộc phiên bản. Đổi script là phiên bản mới, phải duyệt lại trên trang
  Skills. Trang Skills hiện mã nguồn script để người dùng đọc trước khi bật.
- Quét tĩnh kiểu `skills_guard.py` của Hermes (tìm `os.environ`, `socket`, `subprocess`, `open(…, 'w')`, chuỗi mã hóa
  base64…) chỉ để **cảnh báo** trên trang duyệt, không phải hàng rào: sandbox mới là hàng rào.

### 6.2 Luồng một lần chạy

1. Skill người dùng đang được dùng cho lượt chat (đường `skill_router` hiện có, hoặc tool `use_user_skill` của vòng agent). Model của
   skill trả JSON `{"run_script": "<name>", "input": {…}}` thay vì câu trả lời cuối.
2. App kiểm tên script có trong manifest đã duyệt, kiểm `input` theo `input_schema` (tối đa 16 KB).
3. **Card duyệt** trong chat: tên skill, tên và mô tả script, hash ngắn, toàn văn `input`, giới hạn thời gian. Hai nút
   «Cho phép một lần» / «Từ chối và góp ý». Không có "luôn cho phép" (quyết định đã chốt của dự án). Chưa bấm thì không
   chạy gì.
4. Chạy trong sandbox (6.3). Kết quả: stdout (tối đa 64 KB, phải là JSON hoặc văn bản), mã thoát, thời gian.
5. Kết quả quay lại model của skill **như dữ liệu không tin cậy** (cùng cách xử lý OCR và tệp đính kèm hiện nay), model
   viết câu trả lời cuối. Địa chỉ trong kết quả không thành link bấm được. Script không gọi được tool nào khác của app.
6. Receipt trong lịch sử chat: skill, script, hash, thời gian, mã thoát. Tracing chỉ ghi metadata; chỉ ghi toàn văn
   input/output khi Langfuse ở localhost, như quy tắc tracing hiện tại.

### 6.3 Sandbox

- `wasmtime` (gói pip) chạy `python.wasm` (CPython build cho WASI) đi kèm app trong thư mục `vendor/`, với hash cố định
  được kiểm khi nạp.
- Mỗi lần chạy: thư mục tạm mới chứa bản sao `scripts/` của phiên bản đã duyệt và `input.json`. Chỉ thư mục này được
  preopen (đọc và ghi trong nó); ngoài ra không có hệ tệp. Không biến môi trường nào từ app; `argv` cố định.
- Giới hạn: bộ nhớ 256 MB, thời gian theo `timeout_seconds` (epoch interruption), stdout/stderr bị cắt ở 64 KB. Hết giờ
  hoặc vượt giới hạn thì dừng, báo "script vượt giới hạn" và không có kết quả nửa vời.
- wasmtime chạy trong tiến trình con `sandbox_worker.py` (không import gì của app, không đọc `.env`, môi trường chỉ có
  vài biến hệ thống). Epoch chỉ dừng được mã wasm: script chờ trong lời gọi host (`time.sleep`) không bị nó cắt, nên
  `sandbox.run` kill tiến trình con ở `timeout + GRACE` (10 s) hoặc ngay khi bấm Dừng (review skill 2026-12-08). Module
  `python.wasm` biên dịch một lần và lưu cạnh nó (`python-wasmtime-<phiên bản>.cwasm`).
- Xóa thư mục tạm sau khi chạy. Không có trạng thái giữa hai lần chạy.
- Chạy trong luồng nền của server, một script một lúc cho mỗi phiên; nút Dừng của chat hủy được lần chạy.

### 6.4 Dữ liệu cá nhân

Mặc định script chỉ nhận `input` mà model của skill viết ra và sinh viên đã thấy nguyên văn trong card duyệt. Không có
đường nào để script tự đọc lịch, điểm hay hồ sơ. Nếu sau này cần (ví dụ tính tiến độ từ điểm đã lưu), skill khai báo
`data_scopes` và card ghi rõ dữ liệu nào được đưa vào; việc đó là một đề xuất riêng.

## 7. Việc cần làm khi được duyệt

1. Thử nghiệm: chạy `python.wasm` bằng `wasmtime` trên Windows, đo thời gian khởi động và kiểm việc không mở được tệp
   ngoài preopen, không mở socket. Nếu khởi động quá chậm (vài giây) thì báo lại trước khi làm tiếp.
2. `app/skill_runtime/custom_skills/sandbox.py`: chạy một script với giới hạn; test với script độc (đọc `.env`, mở socket,
   vòng lặp vô hạn, cấp phát RAM lớn, in 10 MB, ghi ra ngoài thư mục tạm): mọi trường hợp đều bị chặn.
3. `skill_package.py`: capability `script`, khối `scripts`, hash, giới hạn kích thước; trang Skills hiện mã và cảnh báo
   quét tĩnh.
4. Card duyệt và receipt (dùng lại cơ chế xác nhận của TaskAgent), nút Dừng, tracing.
5. Tài liệu (`user_skills/skill.md`, `skills/CLAUDE.md`, `docs/local_skills.md`), tracker, test kiến trúc (module mới
   thuộc tầng skill `custom_skills`).
6. Không có eval trả phí bắt buộc (prompt hiểu ý định không đổi); thử với một model thật chỉ khi chủ dự án cho phép.

## 8. Cần chủ dự án chốt

1. Chọn phương án A (WebAssembly, chỉ thư viện chuẩn), hay chấp nhận B/C/D?
2. Thêm phụ thuộc: gói `wasmtime` và tệp `python.wasm` (khoảng vài chục MB) vào bản cài app. Đồng ý không?
3. Giới hạn mặc định: 10 s (tối đa 30 s), 256 MB RAM, 64 KB đầu ra. Có muốn khác không?
4. Script chỉ chạy khi sinh viên nhờ đích danh skill đó, hay cả khi bộ chọn skill tự chọn skill đó? (Dù cách nào, mỗi lần
   chạy vẫn hỏi duyệt.)
5. Giai đoạn đầu không cho script nhận dữ liệu cá nhân đã lưu (mục 6.4). Đồng ý không?

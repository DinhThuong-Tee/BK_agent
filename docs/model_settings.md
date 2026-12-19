# Cài đặt model

Trang Cài đặt model được viết lại ngày 30/11/2026 theo yêu cầu của chủ dự án. Tài liệu này ghi cách trang hoạt động và các quyết định đã chốt, để không phải hỏi lại.

## Yêu cầu và quyết định

Yêu cầu của chủ dự án:

- có một model mặc định;
- có danh sách model chia theo loại LLM, OCR, mỗi model bật/tắt được (tab Embedding bị bỏ khỏi trang ngày 04/12/2026 theo yêu cầu chủ dự án);
- chọn được model cho agent;
- có nút và modal để thêm một model (base URL, API key, tên model, model ID);
- có phần nâng cao để chỉnh từng model (reasoning, temperature, thinking…);
- khi tải app về, app tự cài Ollama và dùng Ollama làm model mặc định. Đã đổi ngày 09/12/2026 theo chủ dự án: app không tự cài; lần đầu chưa có model thì mời thêm key API hoặc bấm «Tải về Ollama» ở trang này (mục «Ollama chỉ tải khi sinh viên bấm»).

Quyết định đã chốt (hỏi ngày 30/11/2026):

| Câu hỏi | Quyết định |
|---|---|
| Các phần của trang cũ (đăng nhập OpenRouter/ChatGPT/Claude, thứ tự ưu tiên, đếm lượt, đánh dấu «không huấn luyện») | Bỏ hết, làm trang mới đơn giản |
| Chọn model cho agent ở mức nào | Theo từng việc: agent, trả lời quy chế, đọc ảnh |
| Embedding dùng vào đâu | Chủ dự án muốn dùng để tạo vector cho câu hỏi lúc gửi. Chưa làm được, lý do ở mục Embedding |
| `localhost:30001` | Tạm thời chưa làm gì |
| Ollama | Cài tự động khi mở app lần đầu, không hỏi, và làm model mặc định |

## Khái niệm

Một **model** gồm:

- **loại:** `llm`, `embedding` hoặc `ocr`;
- **base URL:** địa chỉ API kiểu OpenAI, phải là `https://`, hoặc `http://` tới chính máy này;
- **model ID:** tên gửi tới API;
- **tên hiển thị:** tên ghi trên trang;
- **API key:** không bắt buộc;
- **công tắc** bật/tắt;
- **tùy chọn nâng cao.**

Trang và ô chọn trong chat hiện **tên hiển thị** của model, nếu tên để trống thì hiện model ID. Model ID nằm ở dòng phụ dưới tên. Model Ollama có sẵn tên là «Ollama»; tên cũ «Ollama trên máy» được đổi khi đọc file (chủ dự án yêu cầu ngày 30/11/2026, kèm việc bỏ chữ «trên máy» ở mọi chỗ trong phần model).

**Model mặc định** là một model LLM đang bật. Model LLM đầu tiên được thêm tự thành mặc định.

**Model cho từng việc** (`tasks`):

| Việc | Dùng cho | Khi không chọn |
|---|---|---|
| `agent` | phân tích yêu cầu, vòng agent, bộ chọn skill, skill mở rộng, chat dự án | dùng model mặc định |
| `answer` | trả lời câu hỏi quy chế | dùng model mặc định |
| `ocr` | đọc ảnh tải lên; chỉ nhận model loại OCR. Model OCR trên Ollama của máy chỉ được tính là có khi Ollama đang chạy và đã tải model đó (`ollama_setup.usable`); không thì như khi không chọn | chỉ đọc chữ bằng Tesseract trên máy |

Model được dùng là model đầu tiên đang bật theo thứ tự (`model_router.chain`):

1. model chọn ở bộ chọn model trong chat cho cuộc trò chuyện đó (chỉ việc dùng LLM);
2. model của việc đó;
3. model mặc định.

**Model lỗi thì dừng, không có dự phòng** (chủ dự án, 02/12/2026). Chỉ gọi đúng một model. Lỗi có thể tự hết (429, quá thời gian, mất kết nối, 408, 5xx, trả về rỗng) thì gọi lại **chính model đó** đúng một lần sau 1 giây, hoặc theo `Retry-After` khi không quá 5 giây (chủ dự án, 19/12/2026); key sai, hết tiền, sai model ID, câu trả lời bị cắt vì hết token, hay câu trả lời đang hiện dở thì không gọi lại. Nếu vẫn lỗi (429/hết lượt, 402, quá thời gian, mất kết nối, key bị từ chối, model ID không có, mã lỗi khác), trả về rỗng, hoặc câu trả lời JSON bị cắt vì hết token, thì `RoutedClient` (`app/core/models/client.py`) ném `model_router.ModelFailed`:

- không thử model kế tiếp (kể cả model mặc định);
- không dùng các đường thay thế không cần model: trích nguyên văn đoạn quy chế, hiểu yêu cầu bằng luật trong code, bỏ qua skill mở rộng rồi trả lời quy chế khi bộ chọn skill lỗi;
- lượt chat dừng ngay (`ModelFailed` là một `progress.Stopped`, nên vòng agent trả trạng thái chat về như trước lượt, trừ lượt agent đã xong ít nhất một bước: lượt đó được giữ ở `interrupted` cùng các bước đọc đã xong để nhắn “tiếp tục” làm tiếp), và `chat_api.one_turn` trả lời bằng thông báo nêu tên model, model ID và lý do, kèm link Cài đặt model. Thông báo được lưu vào lịch sử cuộc trò chuyện (`generated_by` = `model-error`);
- chưa có model nào thì báo «Chưa có model nào dùng được…»;
- đọc ảnh tải lên trả 503 với cùng thông báo.

Câu trả lời quy chế bị cắt vì hết token nhưng vẫn có chữ thì vẫn hiện, kèm câu báo chưa đầy đủ như trước. Chế độ `MODEL_SOURCE=env` (chỉ cho nhà phát triển, test và eval) giữ cách cũ: model dự phòng trong `.env` và các đường thay thế.

Tắt hoặc xóa một model thì model đó không còn là mặc định hay model của việc nào nữa. Nếu đó là model mặc định, model LLM đang bật kế tiếp lên thay.

## Nâng cao

Mỗi model có các tùy chọn sau. Ô để trống thì dùng giá trị của từng chỗ gọi trong app, ví dụ trả lời quy chế gửi `temperature` 0,2.

| Tùy chọn | Gửi đi như thế nào |
|---|---|
| Temperature (0–2), Top P (0–1), Max tokens | thay giá trị của chỗ gọi |
| Reasoning effort (thấp/vừa/cao) | `reasoning_effort` |
| Thinking | Tự động: model DeepSeek gửi `thinking: disabled`, như đường `.env` cũ. Bật/Tắt: gửi `extra_body.thinking.type` |
| Thời gian chờ (5–600 giây) | timeout của lần gọi |

## Ollama chỉ tải khi sinh viên bấm

App không bao giờ tự cài Ollama hay tự tải model (chủ dự án, 2026-12-09).

**Lần mở app đầu tiên** của một bản cài mới (chưa có `data/model-settings.json`): danh sách model trống, chưa có model mặc định. Trang chat hiện gợi ý `ModelHint`: «Chưa có model AI để trả lời», mời vào Cài đặt model để thêm key API của một model, hoặc tải Ollama về máy. Lệnh `/` và nhắc lịch vẫn dùng được.

**«Tải về Ollama»** nằm ở mục «Ollama trên máy này» của trang Cài đặt model (`POST /v1/models/ollama/setup`, `ollama_setup.start`). Bấm nút thì app chạy nền:

1. Tải bản standalone `ollama-windows-amd64.zip` (khoảng 1,7 GB) từ ollama.com (chuyển sang release GitHub của Ollama), giải nén vào thư mục riêng, kiểm tra chữ ký số của `ollama.exe`, rồi mới chuyển vào `data/ollama`. Không cài gì cho Windows: không có cửa sổ, biểu tượng khay hay mục Start menu của Ollama.
2. Mở Ollama và tải model `qwen2.5:7b` (khoảng 4,7 GB) vào `data/ollama/models`. Nếu máy chủ của Ollama bị chặn, app tải bản tương đương từ Hugging Face.
3. `use_ollama_model` thêm model `ollama` (`http://127.0.0.1:11434/v1`) vào danh sách, và đặt làm mặc định nếu chưa có model mặc định.

Trong lúc tải, mục đó (và gợi ý trong chat, khi Ollama là mặc định) hiện thanh tiến độ; nếu lỗi thì có nút «Thử lại».

**Ollama chạy trong app** (chủ dự án, 2026-12-09): chương trình nằm ở `data/ollama` (`ollama.exe`, `lib/`), model ở `data/ollama/models` (`router.OLLAMA_HOME`, `OLLAMA_MODELS`; app đặt biến `OLLAMA_MODELS` khi mở Ollama). Thư mục người dùng của tiến trình Ollama (`USERPROFILE`, `HOME`) cũng là `data/ollama`, nên khóa `id_ed25519` và cache của nó nằm ở `data/ollama/.ollama`, không ở `~/.ollama` của Windows. Chỉ bản này được tính là đã cài; Ollama cài cho Windows không bao giờ được tìm hay mở.

**Những lần mở sau:** nếu có `data/ollama/ollama.exe` mà Ollama chưa chạy, app mở `ollama.exe serve` không cửa sổ. Nếu model mặc định là Ollama, app còn tải model khi chưa có; nếu không, chỉ mở. Model đọc ảnh chưa tải thì phải tải tay (`data\ollama\ollama.exe pull <model>` khi app đang chạy).

**Ollama tắt theo app:** tiến trình Ollama được gắn vào một Windows job có cờ `KILL_ON_JOB_CLOSE` (`ollama._tie_to_app`), nên nó và các tiến trình chạy model tắt khi tiến trình app kết thúc, kể cả khi app bị tắt đột ngột; lúc tắt bình thường `ollama.stop` cũng dừng nó.

**Đổi giá trị mặc định qua `.env`** (`router._ollama_base_from_env`): `OLLAMA_BASE_URL` (chỉ nhận `127.0.0.1`, `localhost` hoặc `::1` kèm cổng; giá trị khác bị bỏ qua và ghi cảnh báo), `OLLAMA_DEFAULT_MODEL`, `OLLAMA_EXE`. Khi app tự mở Ollama, nó đặt `OLLAMA_HOST` theo địa chỉ này. Mục `ollama` đã lưu trong `data/model-settings.json` vẫn giữ base URL cũ; muốn đổi thì sửa ở trang «Cài đặt model».

**Chế độ dev** (`MODEL_SOURCE=env`) không mở Ollama lúc khởi động.

Sinh viên vẫn thêm được model khác và chọn làm mặc định. Model `ollama` tắt được. Khi có lần tải mới, `use_ollama_model` ghi model vừa tải vào mục `ollama`, và chỉ đặt Ollama làm mặc định nếu chưa có model mặc định.

## Embedding

Trang «Cài đặt model» không còn tab Embedding và không thêm được model embedding (chủ dự án, 04/12/2026). Server vẫn nhận loại `embedding` trong `data/model-settings.json` nhưng **không dùng** nó.

Chủ dự án muốn dùng model embedding để tạo vector cho câu hỏi lúc gửi. Việc này không làm được nếu chỉ đổi model cho câu hỏi. Lý do:

- Vector của câu hỏi chỉ so được với vector của kho văn bản khi cả hai do cùng một model tạo ra.
- Kho quy chế hiện được tạo vector bằng E5 chạy trên máy (`.cache/embeddings/`).
- Tạo vector câu hỏi bằng model khác thì kết quả tìm kiếm sẽ sai.

Muốn dùng model embedding khác thì phải dựng lại chỉ mục vector của quy chế bằng chính model đó. Việc dựng lại gọi API embedding cho vài nghìn đoạn văn và có thể tốn phí. GraphRAG có embedding riêng, nằm trong `settings.yaml`, không thuộc trang này.

## Dữ liệu và API

**Dữ liệu:**

- `data/model-settings.json` (`version: 2`) gồm `models`, `default`, `tasks`.
- Key lưu trong `data/model-keys.bin` (DPAPI) theo id model. API không bao giờ trả key về, trang chỉ hiện `…1234`.
- File phiên bản 1 (các nguồn, thứ tự, đăng nhập) được chuyển đổi một lần khi đọc:
  - nguồn có key và Ollama thành model: model chat thành LLM, model vision thành OCR;
  - key được chuyển theo;
  - nguồn đầu tiên trong thứ tự cũ thành model mặc định;
  - Ollama vision thành model OCR của việc `ocr`, vì trước đây ảnh do Ollama đọc;
  - đăng nhập ChatGPT/Claude bị bỏ.

**API** (`/v1/models`, mọi lệnh ghi cần trang của chính app, `require_local_json`):

| Lệnh | Việc |
|---|---|
| `GET /settings` | toàn bộ trạng thái: models, default, tasks, model mỗi việc đang dùng, trạng thái Ollama |
| `GET /status` | gợi ý cho trang chat (`ready`, `default_is_ollama`, `ollama`) |
| `POST /items` | thêm model |
| `POST /items/{id}` | sửa model (tên, model ID, base URL, key, `clear_key`, bật/tắt, `options`) |
| `POST /items/{id}/remove` | xóa model và key của nó |
| `POST /default` | đặt model mặc định |
| `POST /tasks` | đặt model cho từng việc |
| `POST /test` | «Kiểm tra kết nối»: đọc `GET {base_url}/models` bằng key, không gọi model |
| `GET` / `POST /ollama/setup` | tiến độ cài Ollama; cài lại |
| `GET /choices?session_id=` | danh sách cho ô chọn model trong chat: các LLM đang bật, «Tự động» đang là model nào, lựa chọn của cuộc trò chuyện |

**Chọn model ngay trong chat** (chủ dự án chọn ngày 30/11/2026; `web/src/chat/ModelPicker.tsx`):

- Ô chọn nằm ở góc phải dưới ô nhập, thay dòng «BK-Copilot · Tự động».
- Ô liệt kê «Tự động» (dùng các model trên trang này) và **các model LLM đang bật**. Công tắc bật/tắt trên trang là điều kiện để một model hiện ra.
- Lựa chọn thuộc về từng cuộc trò chuyện:
  - mỗi tin nhắn gửi kèm `model` (`ChatRequest.model`, là id model hoặc `auto`);
  - server lưu lựa chọn vào trạng thái phiên (`model_choice`, qua `chat_api.conversation_model`);
  - mở lại cuộc trò chuyện thì ô hiện đúng model đã chọn (`GET /v1/models/choices?session_id=…`).
- Cuộc trò chuyện mới bắt đầu bằng «Tự động».
- Một model đã tắt hoặc đã xóa thì không còn trong danh sách, và cuộc trò chuyện tự quay về «Tự động».
- Chế độ dev hoặc khi chưa có model LLM nào đang bật: ô chọn ẩn và tin nhắn không gửi kèm `model`.

Không có lệnh chat để đổi model (lệnh này bỏ ngày 11/12/2026): chọn ở ô chọn model trong chat, hoặc xem model mỗi việc đang dùng trên trang này.

**Test:**

- `tests/models/test_model_router.py`
- `tests/models/test_ollama_setup.py`
- `web/src/pages/ModelSettingsPage.test.tsx`
- `web/src/chat/ModelHint.test.tsx`

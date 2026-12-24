# 14. Đọc từng đoạn: `task_agent.py` (nháp, xác nhận, biên nhận)

[Về mục lục](00_muc_luc.md) · Mã nguồn: [task_agent.py](../../app/core/tasks/task_agent.py)

Số dòng theo commit `e82b2ab`. Đây là file **quan trọng nhất về an toàn**: mọi việc có tác động đều đi qua nó.

## 0. Bản đồ

```
handle            cửa vào: từ chối mật khẩu, đọc trạng thái, khóa phiên
 └─ _handle       biên nhận -> ảnh đính kèm -> hiểu ý định -> luật kiểm bằng code
                  -> giành quyền -> thực hiện -> ghi sổ
     └─ execute -> _execute_task_action     máy trạng thái của một việc
_assemble         ghép mixin của các skill thành class TaskAgent
```

Trạng thái của một phiên là một dict lưu trong cơ sở dữ liệu. Các khóa chính: `pending` (bản nháp đang chờ), `history`,
`agent_run`, `uncertain_task`, `attachment_id`.

## 1. Đầu file (dòng 1–124)

- **`ACTION_WORDS`, `action_words`** (29–44): đổi tên hành động thành tiếng Việt để hiện bước. Hành động của skill mới
  chưa có trong bảng thì dùng tên skill.
- **`remember_done`** (54–71): bản nháp đã thực hiện được ghi vào `MEMORY.md` bằng code. Chỉ ghi tên, không ghi giờ hay
  điểm. Cả hàm nằm trong `try/except`: ghi nhớ hỏng không được làm hỏng lượt chat.
- **`_main_path`** (74–78): import bên trong hàm để tránh vòng import, và để test chỉ cần thay một chỗ.
- Dòng 88–94 import nằm giữa file. Đây là dấu vết của lịch sử chỉnh sửa, không phải mẫu nên học theo.
- **`UNCERTAIN_TASK`** (98–99): câu dùng khi không biết thao tác trước đã chạy chưa.
- **`FORCED_INTENT`** (103): `ContextVar` cho phép mã khác (vòng agent, MCP) đưa sẵn ý định, **bỏ qua model ý định**
  nhưng mọi bước kiểm phía sau vẫn chạy.
- **`RECORD_MESSAGES`** (106): phiên ẩn của MCP không tạo cuộc trò chuyện ở thanh bên.
- **`credential_refusal`** (119–126): chuỗi giống token bot hoặc câu có mật khẩu thì từ chối, không lưu, không gửi model.

## 2. Hàm phụ (dòng 129–150)

`default_clarification` chọn câu hỏi lại theo dữ liệu đã thấy.

`mark_task_outcome_unknown` chuyển bản nháp sang `uncertain_task`:

```python
pending['confirmed'] = False
pending['execution_unknown'] = True
state['uncertain_task'] = pending
state['pending'] = None
```

Ý nghĩa: **rút lại sự đồng ý**. Không có đường nào để nó tự chạy lại.

## 3. Mixin và hook (dòng 153–208)

`TaskAgentCore` chỉ là khung. Skill góp phương thức qua mixin. Ba hàm làm việc đó:

```python
def _hooks(self, name):
    for cls in type(self).__mro__:
        function = cls.__dict__.get(name)
```

`__mro__` là thứ tự Python tra phương thức qua các class cha. Gọi `self.before_turn()` bình thường chỉ chạy bản **đầu
tiên**; vòng lặp này chạy bản của **mọi** mixin.

- `_run_hooks`: chạy tất cả.
- `_first_hook`: chạy tới khi có cái trả về khác `None`.
- `add_turn_notices`: skill nhắn thêm điều cần báo (ví dụ tệp thời khóa biểu đã đổi). Một hook hỏng chỉ ghi log. So
  `repr(state)` trước và sau để chỉ lưu khi có đổi.

## 4. `handle`: cửa vào (dòng 210–231)

Trả `None` nghĩa là "việc này không phải của tôi", nơi gọi sẽ đi nhánh khác (hỏi đáp quy chế).

| Dòng | Điều kiện | Kết quả |
|---|---|---|
| 211 | có mật khẩu/token | từ chối |
| 218 | không có phiên và không giống tác vụ | `None` |
| 220–223 | tác vụ mà thiếu `session_id` hoặc `request_id` | yêu cầu bổ sung |
| 224 | câu hỏi thường trong chat đang yên | `None`, không tốn model ý định |
| 226–229 | "ok" trong chat dự án khi không có gì chờ | `None`, để trợ lý dự án trả lời |
| 230 | còn lại | khóa phiên rồi `_handle` |

`with session_lock(session):` bảo đảm hai tin cùng phiên không chạy chồng; phiên khác không bị chặn.

## 5. `_handle`: bảy chặng

### Chặng 1: dọn việc dở và tra biên nhận (233–249)

```python
if pending.get('confirmed') and pending.get('execution_state') in {None, 'running'}:
    mark_task_outcome_unknown(state)
```

Đang giữ khóa phiên mà thấy một việc "đang chạy" thì lần chạy đó đã chết (app tắt). Đánh dấu **chưa rõ**.

Sau đó tra biên nhận theo `request_id`:

- cùng mã nhưng nội dung khác → lỗi 409;
- đã có kết quả → trả y kết quả cũ;
- chưa có → báo đang xử lý hoặc bị gián đoạn.

### Chặng 2: tệp đính kèm (250–261)

Tệp chỉ đọc được trong phiên của nó và hết hạn sau một giờ. Tệp nhớ từ trước đã hết hạn thì **quên đi** thay vì chặn mọi
lượt sau (dòng 256–258).

### Chặng 3: hiểu ý định (262–300)

Thứ tự ưu tiên, từ rẻ và chắc đến đắt và mơ hồ:

1. `request.control` (bấm nút) — không gọi model;
2. `FORCED_INTENT` — dựng bằng code;
3. chỉ gửi tệp không lời → hỏi lại, không đoán;
4. gọi model ý định, có thể Dừng.

Ba kiểu lỗi:

- `ValidationError`: dữ liệu model trả sai. Riêng điểm chữ sai thì nêu đúng thang điểm.
- `IntentUnderstandingUnavailable`: model hỏng. Nếu tin **không yêu cầu làm gì** và không có việc dở thì vẫn trả lời từ
  quy chế. Nếu đang có nháp thì giữ thẻ lại trên trang.
- lỗi khác: báo chưa thực hiện.

Đây là **suy giảm có kiểm soát**: hỏng bộ phân loại không làm chết cả app, nhưng cũng không đoán thay.

### Chặng 4: luật bằng code đè lên model (301–351)

Đây là phần đáng đọc nhất. Model đề xuất, **code quyết định**.

| Dòng | Luật | Chống lỗi gì |
|---|---|---|
| 303–304 | model bảo `confirm` mà chữ người dùng không phải xác nhận → hỏi lại | model tự suy ra sự đồng ý |
| 306–308 | thay dữ kiện đã lưu phải gõ "chốt thay thế" hoặc bấm đúng nút | ghi đè nhầm hồ sơ |
| 309–310 | tương tự cho `cancel` | hủy nhầm |
| 311–314 | "ok nhưng…", "ừ mà khoan…" khi có nháp → hỏi lại | đồng ý có điều kiện bị coi là đồng ý |
| 315–318 | model hỏi lại nhưng câu thật ra là hỏi quy chế | hỏi vòng vo |
| 326–337 | mã lớp, mã môn phải **xuất hiện trong lời người dùng hoặc tệp** | model bịa mã lớp |
| 341–347 | mã môn trong dữ kiện hồ sơ cũng vậy | lưu "môn bịa" |
| 349–351 | "xóa tất cả" chỉ giữ khi người dùng thật sự nói vậy | xóa hàng loạt |

Biểu thức `(?<![A-Z0-9._-])CODE(?![A-Z0-9._-])` nghĩa là mã phải đứng riêng, không nằm trong một chuỗi dài hơn.

Chặng này trả lời câu hỏi "làm sao tin được model?": **không cần tin**, chỉ nhận giá trị có bằng chứng.

`advisory` (319–324) thì lưu yêu cầu và trả `None`.

### Chặng 5: giành quyền (352–360)

```python
claimed, previous = chat_store.claim_receipt(session, request_id, fingerprint)
```

`claim_receipt` dùng `INSERT OR IGNORE`: chỉ một bên chèn được dòng. Kiểm tra ở chặng 1 rồi mà vẫn cần chặng này, vì
"xem rồi mới ghi" không an toàn khi có nhiều tiến trình; **chèn nguyên tử** thì an toàn.

`confirmed_draft = dict(...)` chụp bản nháp trước khi thực hiện, để ghi nhớ sau.

### Chặng 6: thực hiện và xử lý lỗi (361–417)

- Hạn của bản nháp chỉ áp cho bản **chưa** xác nhận (366): bản đã xác nhận có thể đang chờ đăng nhập.
- Hạn hỏng hoặc thiếu múi giờ → coi như hết hạn (369–371): nghi ngờ thì chọn phía an toàn.
- Nháp hết hạn mà tin mới không liên quan → bỏ nháp, làm việc mới (375–379).
- `agent_run` → vòng agent (chương 13); còn lại → `execute`.

Xử lý lỗi theo một câu hỏi duy nhất: **việc đã được xác nhận chưa?** Rồi → có thể đã chạy một phần → "chưa rõ kết quả".
Chưa → nói chưa hoàn tất.

`progress.Stopped` thì **nhả biên nhận** (394) để "Thử lại" chạy được.

Mã lỗi HTTP được đổi thành câu dễ hiểu: 401/403 → đăng nhập; 409 → dữ liệu đã đổi; 429 → chờ.

### Chặng 7: ghi sổ (418–463)

1. trạng thái `running` chuyển thành `waiting` (đã chạy xong lượt này);
2. kết quả chờ xác nhận → gắn nút `confirm_action` (chứa hash, hạn);
3. lượt chỉ đọc → **giữ thẻ nháp** trên trang;
4. cập nhật `history` (10 tin cũ + 2 tin mới);
5. việc xong → đóng run, quên tệp, ghi vào trí nhớ;
6. lưu trạng thái → **biên nhận** → tin nhắn.

Cả chặng nằm trong `try` riêng: đến đây việc có thể đã chạy, nên lỗi lưu trữ phải trả "chưa rõ" và vẫn cố ghi biên
nhận. Nếu không, "thử lại" sẽ nhận "đang xử lý" mãi mãi.

## 6. `execute` và `_execute_task_action` (dòng 465–575)

`execute` chỉ chạy hành động **có skill khai báo**, còn lại từ chối, không đoán.

| Hành động | Xử lý |
|---|---|
| `tasks_list` | bảng việc đang giữ; thay `\|` và xuống dòng để không vỡ bảng |
| `task_switch` | mở lại việc cũ; sự đồng ý trước đã bị bỏ, phải xem lại |
| `agent_run` | vòng agent |
| `cancel` | cần đúng `draft_id`; dữ liệu đã lưu trước đó không bị động tới |
| `clarify` | giữ dữ kiện đã hiểu; `links=[]` |
| đọc/kết nối (`opens_task` sai) | gọi thẳng phương thức của skill |
| `confirm` | kiểm rồi đặt `confirmed`, chuyển thành `resume` |
| `resume` | chạy tiếp bản nháp hoặc run dở |
| hành động mới | tạo bản nháp `pending` |

### Đoạn xác nhận (537–550)

```python
refused = confirmations.refusal(state['pending'], draft_id, draft_hash, now_local())
...
state["pending"]["confirmed"] = True
state["pending"]["confirmed_at"] = ...
state["pending"]["execution_state"] = 'running'
chat_store.put_state(session, state)      # LƯU TRƯỚC KHI LÀM
intent = Intent(action="resume")
```

Lưu **trước** khi gọi hệ thống ngoài. App chết giữa chừng thì lần sau chặng 1 thấy `running` và biết là chưa rõ.

### Giữ mã việc (566–570)

Bản nháp đang thiếu thông tin, người dùng bổ sung, thì giữ nguyên `task_id`. Việc khác thì cất việc cũ
(`archive_pending`) và tạo mã mới.

Cuối cùng `getattr(self, declared.method)(...)`: gọi phương thức theo **tên chuỗi** mà skill khai báo.

## 7. Ghép class (dòng 578–597)

```python
cls = type("TaskAgent", (*mixins, TaskAgentCore), {...})
```

`type(tên, các_class_cha, thuộc_tính)` tạo class lúc chạy. Dòng `assert` kiểm: mọi phương thức được khai báo phải có
mixin cung cấp, thiếu thì lỗi ngay khi ghép.

`__getattr__` ở **cấp module** (590) chỉ được gọi khi truy cập tên chưa tồn tại. Nhờ đó `TaskAgent` được ghép ở lần dùng
đầu, tránh vòng import: registry import skill, skill import module này.

## 8. Năm câu tự kiểm tra

1. Model trả `action = confirm` khi người dùng gõ "để mình xem đã". Dòng nào chặn?
2. Vì sao phải lưu trạng thái trước khi thực hiện?
3. Gửi hai lần cùng `request_id` cùng nội dung thì nhận gì? Khác nội dung thì sao?
4. Bản nháp đã xác nhận vì sao không có hạn? (Gợi ý: skill đăng ký tự đặt hạn riêng bằng `confirmed_at`.)
5. Thêm một hành động mới mà quên viết phương thức, khi nào phát hiện?

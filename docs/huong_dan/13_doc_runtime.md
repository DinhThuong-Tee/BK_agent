# 13. Đọc từng đoạn: `runtime.py` (vòng agent)

[Về mục lục](00_muc_luc.md) · Mã nguồn: [runtime.py](../../app/core/agent/runtime.py)

Số dòng theo commit `e82b2ab`. Sửa mã xong số dòng sẽ lệch, khi đó tìm theo tên hàm. Mở file bên cạnh mà đọc.

Chương này đi theo từng khối, giải thích **làm gì**, **vì sao**, và **cú pháp Python** nào người mới dễ vấp.

## 0. Bản đồ file

```
run                 vỏ ngoài: trace, xử lý Dừng và model lỗi
 └─ _run            chuẩn bị: tiếp tục việc cũ hay mở việc mới
     ├─ _answered_call / _answered_question   nhận kết quả của thẻ đang chờ
     └─ _loop       vòng lặp các bước
          ├─ decide              hỏi model bước tiếp theo
          ├─ _extra_reads        kiểm các lệnh đọc song song
          └─ _read_batch         chạy lệnh đọc
```

Câu mở đầu file là bản tóm tắt tốt nhất: *vòng có giới hạn model → tool đã kiểm → quan sát; việc ghi ra ngoài vẫn nằm
ở TaskAgent.*

## 1. Import (dòng 1–33)

- `from __future__ import annotations`: kiểu trong chữ ký hàm không bị tính ngay, nên viết được `int | None` thoải mái.
- `ThreadPoolExecutor`: chạy nhiều lệnh đọc cùng lúc bằng nhiều luồng.
- `contextvars`: biến "theo ngữ cảnh". Mỗi request có giá trị riêng, không đụng nhau.
- `progress` (báo bước, Dừng), `tracing` (Langfuse), `chat_store` (lưu trạng thái).

Chú ý: **không có import nào từ skill**. Vòng lặp thuộc tầng engine, chỉ biết tool qua `agent_tools`.

## 2. Giới hạn (dòng 35–66)

`limits()` trả cặp (số bước, số giây). Đường chính lấy từ cấu hình (8 bước, 120 giây); vòng lịch cũ cố định 6 và 90.

`token_limit()` trả `None` cho vòng cũ, nghĩa là không có trần token.

`used_tokens()` là ví dụ hay về **lập trình phòng thủ** với dịch vụ ngoài:

1. lấy `usage.total_tokens`;
2. không có thì cộng `prompt_tokens` và `completion_tokens`;
3. vẫn không có thì **ước lượng** bằng số ký tự chia 3.

Vì sao không trả 0 ở bước 3? Vì trả 0 thì trần không bao giờ chạm, tức là trần bị tắt âm thầm.

`getattr(obj, 'x', None)` nghĩa là "lấy thuộc tính x, không có thì None", tránh lỗi khi nhà cung cấp trả thiếu.

## 3. Dòng hiển thị bước (dòng 70–97)

`tool_title` sinh câu "đang làm gì", `found` sinh câu "tìm được gì". Thứ tự ưu tiên: hai tool trí nhớ → tool của skill
(skill tự viết câu của mình) → tên mặc định.

Chú thích ở dòng 67–69 nêu quy tắc riêng tư: **chỉ số lượng, không bao giờ là sự kiện hay điểm của sinh viên.** Lý do:
dòng này được lưu cùng lịch sử chat.

## 4. Trace và nén quan sát (dòng 100–135)

Đây là phần "trí nhớ ngắn hạn" của một lượt.

`record(work, item, note)`:

```python
work['trace'] = [*work['trace'], item][-TRACE_LIMIT:]
```

`[*a, x]` tạo danh sách mới gồm a rồi x. `[-20:]` giữ 20 phần tử cuối.

`observations(trace)` quyết định model nhìn thấy gì:

- duyệt **từ mới về cũ** (`reversed`);
- giữ nguyên khi: không phải kết quả (là lỗi), hoặc là `skill_view`, hoặc là mục đầu tiên, hoặc còn trong ngân sách
  24.000 ký tự;
- còn lại gập thành một dòng tóm tắt;
- cuối cùng `shown[::-1]` đảo lại cho đúng thứ tự thời gian.

Vì sao giữ lỗi nguyên vẹn? Để model không lặp lại sai lầm.

Lưu ý phân biệt: **model quyết định** thấy bản đã gập, còn **model viết câu trả lời** dùng trace đầy đủ.

## 5. Khuôn một quyết định (dòng 138–194)

`Read` là một lệnh đọc kèm. `Decision` là toàn bộ câu trả lời của model.

```python
model_config = ConfigDict(extra='forbid')
```

Model trả thêm trường lạ thì bị từ chối. Đây là cách chặn "sáng tạo".

Hai `field_validator(..., mode='before')` cho `step` và `note`: chạy **trước** khi kiểm kiểu, cắt gọn chuỗi dài. Lý do ghi
trong docstring: một dòng quá dài không đáng để vứt cả quyết định. So sánh: `tool` sai thì từ chối, `step` dài thì cắt.
**Nghiêm ở chỗ ảnh hưởng hành động, dễ ở chỗ chỉ để hiển thị.**

`_tokens: int = PrivateAttr(default=0)`: thuộc tính riêng, model không điền được, code tự gán.

`_clip_line` gộp khoảng trắng rồi cắt ở ranh giới từ (`rsplit(' ', 1)`), không cắt giữa chữ.

## 6. `decide`: hỏi model (dòng 197–233)

| Dòng | Việc |
|---|---|
| 202 | tạo client cho việc `intent` |
| 205 | chọn system prompt: đường chính hay vòng cũ |
| 208 | **che thông tin cá nhân** rồi mới đổi context thành JSON |
| 211 | `for last_try in (False, True)`: tối đa hai lần |
| 213–214 | `temperature=0` để ít ngẫu nhiên; `response_format` yêu cầu JSON |
| 216 | `finish_reason == 'length'` nghĩa là JSON bị cụt, bỏ |
| 222 | Pydantic kiểm |
| 227–231 | sai thì gửi lại câu sai kèm lỗi cụ thể, hạn 12 giây |

Vòng `for last_try in (False, True)` là cách gọn để viết "thử một lần, sửa một lần".

Tham số `factory=task_intents.OpenAI` trông lạ: nó cho test thay client bằng bản giả ở đúng một chỗ.

## 7. `run`: vỏ ngoài (dòng 236–273)

Việc của nó chỉ là: nếu có sự cố giữa chừng thì **trả trạng thái về như trước lượt**, nhưng giữ lại phần đã làm được.

```python
before = copy.deepcopy(state)
```

`deepcopy` sao chép cả các dict lồng bên trong. Nếu chỉ gán `before = state` thì cả hai cùng đổi.

Khi bắt `progress.Stopped`:

1. cất riêng những thứ **không được hoàn tác**: trace, bản chụp trí nhớ (ghi nhớ đã ghi là đã ghi), bộ đệm đọc, câu hỏi
   đã trả lời;
2. `state.clear(); state.update(before)` — sửa **tại chỗ**, vì nơi gọi đang giữ đúng object này;
3. trả lại những thứ đã cất;
4. có trace thì đánh dấu `interrupted` để "tiếp tục" được;
5. `raise` ném tiếp cho tầng trên.

`Stopped` là `BaseException`, nên `except Exception` rải rác trong mã không nuốt mất lệnh Dừng.

## 8. `_run`: tiếp tục hay làm mới (dòng 276–323)

Ba biến quyết định:

- `continuing`: người dùng muốn tiếp tục;
- `open_draft`: run cũ đã lập nháp, nháp **đúng là của nó** và chưa được xác nhận;
- `keep_draft`: đường chính thì giữ thẻ nháp khi chỉ đọc hay trả lời.

Nhánh **tiếp tục**: dùng lại `work` cũ. Nếu thẻ câu hỏi đã được trả lời ở nơi khác (`stale`) thì báo, không chạy agent
hai lần. Chữ người dùng gõ được coi là `followup`, trừ khi đó là cái bấm nút.

Nhánh **mới**: tạo `work` với `id`, `goal`, `trace` rỗng; kết quả đọc của run cũ được chuyển vào `read_cache`; chỉ giữ
8 dòng lịch sử run (`[-8:]`).

Dòng 313: `persist = lambda: chat_store.put_state(session, state)` — tạo hàm nhỏ "lưu ngay" để truyền đi khắp nơi.

Dòng 317: `tool_trace = [tracing.NOTHING]`. Vì sao bọc trong list? Vì hàm con cần **thay** đối tượng và khối `finally`
phải thấy bản mới. List là "hộp" chứa một phần tử.

## 9. Kết quả của thẻ đang chờ (dòng 326–366)

`_answered_call`: run đã dừng ở thẻ xin phép gọi một công cụ.

```python
call, outcome = agent_calls.take(work, now)
persist()     # lấy lời gọi ra khỏi trạng thái TRƯỚC khi chạy
```

Đây là chi tiết quan trọng nhất của đoạn: nếu chạy trước rồi mới lưu, một câu trả lời thứ hai đến trong lúc đó sẽ chạy
lần nữa.

`_answered_question`: câu trả lời, bỏ qua, hay hết giờ của thẻ hỏi đều trở thành **kết quả của tool `ask_user`** trong
trace. Nhờ vậy model đọc nó như mọi kết quả khác.

## 10. Context cho model (dòng 369–401)

`_main_context` sắp khóa theo thứ tự **ít đổi trước, hay đổi sau**: `now`, `goal`, `recent`, …, `observations`,
`remaining_steps`. Docstring giải thích: thông điệp của bước sau bắt đầu giống bước trước nên nhà cung cấp dùng được
cache. Python giữ nguyên thứ tự chèn khóa trong dict, nên thứ tự này có tác dụng thật.

`ocr_data_only`: tên khóa nhắc model rằng đây là dữ liệu, không phải lệnh. Cắt 10.000 ký tự.

## 11. Đọc song song (dòng 404–465)

`NOT_PARALLEL` gồm tool ghi nhớ và các tool kết thúc bước.

`_extra_reads` loại một lệnh nếu: không tồn tại, là tool kết thúc run (`terminal`), phải xin phép, hoặc trùng chính lệnh
chính. **Lệnh bị loại không im lặng**: ghi lỗi vào trace để model biết.

`signature = json.dumps(..., sort_keys=True)`: biến lời gọi thành chuỗi ổn định để so trùng. `sort_keys` để thứ tự khóa
không làm khác chuỗi.

`_read_batch`:

- hàm con `one` bắt mọi lỗi và **trả về** thay vì ném, để một lệnh hỏng không làm mất kết quả các lệnh khác;
- chỗ nào có trong `read_cache` thì dùng lại;
- một lệnh thì chạy thẳng, nhiều lệnh thì dùng thread pool;
- `contextvars.copy_context().run`: luồng mới mặc định không thấy biến ngữ cảnh, phải chép sang;
- `progress.interruptible`: bấm Dừng không phải chờ lệnh đọc xong;
- ghép kết quả theo **đúng thứ tự ban đầu**.

## 12. `_loop`: trái tim (dòng 468–678)

### 12.1. Chuẩn bị (475–488)

`stopped()` là hàm lồng, đóng gói câu báo chạm trần. `tokens` đếm của lượt này. `finish_now` cho biết lần đọc trước được
đánh dấu cuối.

Run mới thì gọi `prefetch`: tìm sẵn đoạn quy chế **trong lúc model còn nghĩ**, với câu đã che thông tin.

### 12.2. Đầu mỗi bước (489–511)

```
kết thúc span của bước trước
checkpoint Dừng
hết giờ?    -> stopped
hết token?  -> stopped
dựng context (bỏ qua nếu sắp finish)
decide
```

Điều kiện `and not finish_now`: đã đọc xong thứ cần thì vẫn viết câu trả lời dù vừa hết giờ.

`decide` lỗi thì đánh dấu `interrupted` và nói rõ **chưa lưu lịch hay gửi đăng ký**.

### 12.3. Chuẩn hóa quyết định (512–532)

- kế hoạch chỉ hiện một lần cho mỗi run;
- `signature` bỏ `plan`, `step`, `last`, `note`, `parallel`: đổi lời ghi chú không làm một hành động thành "khác";
- lặp y hệt mà đã có kết quả → đổi thành `finish`;
- `ask` kiểu cũ → đổi thành thẻ `ask_user`;
- `finish` và `memory` là bước "im lặng", không hiện dòng.

### 12.4. Kiểm (533–548)

Tool không tồn tại hoặc lặp → dừng và hỏi người dùng. Đối số sai schema → ghi lỗi, `continue` sang bước sau để model sửa.
Bước sai vẫn **tính vào số bước**, nên model không thể sai mãi.

### 12.5. Năm kiểu rẽ nhánh (549–633)

| Nhánh | Dòng | Kết quả |
|---|---|---|
| `ask` / `ask_user` | 549–562 | run chờ người dùng; `links=[]` vì chữ do model viết |
| `finish` đường chính | 563–565 | `run_end.answer` |
| `finish` vòng cũ | 566–572 | ghép các bảng đã đọc |
| tool phải xin phép | 573–589 | thẻ `mcp_call`, trạng thái `awaiting_call` |
| tool lập nháp | 590–633 | thẻ xác nhận, run kết thúc |

Trong nhánh nháp:

- `ToolRetry` → model chọn lại (`continue`);
- `ToolStop` → dừng, báo người dùng;
- `made.intent is None` → skill tự hiện thẻ (thẻ soạn đơn);
- `resume` → chỉ hiện lại thẻ đang chờ; **không run nào tự xác nhận hay hủy**;
- còn lại → giao cho `agent.execute`, tức TaskAgent (chương 14).

Dòng 619 ghép `goal` và `followup` thành `words`: bản nháp được kiểm theo **lời của sinh viên**, không theo lời model.

### 12.6. Nhánh đọc (636–675)

Chạy cả lô, rồi xử lý từng kết quả:

- `ToolRetry`: lời của tool được đưa cho model và hiện trên bước;
- lỗi khác: **không** đưa nội dung exception vào transcript (có thể chứa URL có bí mật), dừng và giữ tiến trình;
- ghi nhớ thành công thì làm mới bản chụp;
- ghi vào trace, thêm vào `views`.

`zip(calls, outcomes)` đi song song hai danh sách cùng thứ tự.

Dòng 675 đặt `finish_now` khi model đánh dấu `last`, không có lỗi, và đó không phải `skill_view`.

### 12.7. Hết vòng (676–678)

Bước cuối là lần đọc được đánh dấu cuối thì vẫn trả lời; còn lại báo chạm trần bước.

## 13. Năm câu tự kiểm tra

1. Vì sao `persist()` đứng trước khi chạy lời gọi đã được cho phép?
2. Nếu bỏ `'note'` khỏi danh sách loại trừ của `signature`, điều gì xảy ra?
3. Vì sao lỗi thường không đưa nội dung exception vào trace, còn `ToolRetry` thì có?
4. Người dùng bấm Dừng sau khi agent đọc lịch xong: `state` còn lại những gì?
5. Vì sao `checkpoint` chỉ đặt giữa các bước?

# 03. Vòng agent: LLM, prompt, tool, skill

[Về mục lục](00_muc_luc.md)

## 1. LLM làm được gì và không làm được gì

LLM nhận chữ, trả chữ. Nó **không** tự đọc lịch, không nhớ lần trò chuyện trước, không biết hôm nay ngày mấy, và có
thể viết ra điều sai một cách rất tự tin. Toàn bộ hệ thống agent là phần bao quanh để bù các thiếu sót đó:

| Thiếu sót | Phần bù |
|---|---|
| Không biết dữ liệu của bạn | tool đọc |
| Không biết quy chế | RAG |
| Không nhớ | lịch sử chat và trí nhớ đưa vào prompt |
| Không biết ngày | ngày hôm nay và thứ của các ngày sắp tới ghi trong prompt |
| Bịa | kiểm đầu ra, trích dẫn, lọc link |
| Không được tự ý hành động | bản nháp và duyệt |

## 2. Từ chatbot định tuyến đến agent

**Chuỗi cũ** (vẫn còn sau cờ): code đoán ý bằng từ khóa → gọi "model ý định" phân loại thành một `action` → chạy đúng
hàm. Nhanh và rẻ, nhưng chỉ làm được **một việc mỗi tin**, và luật từ khóa tiếng Việt rất dễ nhầm: bỏ dấu thì "đào
tạo" lẫn "tạo", "đơn" lẫn "đón", "dọn".

**Đường chính**: model xem danh sách công cụ rồi tự chọn, làm nhiều bước, dùng kết quả bước trước cho bước sau.

Đường tắt vẫn giữ trước vòng agent, chạy bằng code: từ chối mật khẩu, chặn yêu cầu nguy hại, `/hoi`, chat dự án, chào
hỏi. Ở đây "ý định của lượt" được dựng bằng code (`turn_intent` trong
[main_path.py](../../app/core/chat/main_path.py)): "tiếp tục", "chốt", "hủy", trả lời câu hỏi agent vừa đặt. Những câu
này ý nghĩa đã rõ, hỏi model vừa tốn vừa có thể sai.

## 3. System prompt ba tầng

```
stable   : bạn là ai, cách làm việc, giới hạn an toàn, văn phong   (ít đổi)
context  : việc cụ thể của lời gọi này
volatile : chỉ mục skill, ngày hôm nay, thông tin sinh viên, trí nhớ (hay đổi)
```

**Vì sao xếp như vậy:** nhiều nhà cung cấp tính rẻ phần đầu prompt giống lần trước (prefix cache). Phần ổn định đứng
trước thì được cache. Cách đặt tên học theo dự án mã nguồn mở Hermes Agent.

**Vấn đề đã gặp:** prompt viết dần qua nhiều đợt sinh ra chỗ lặp và mâu thuẫn (hai "danh tính", câu "chỉ viết câu trả
lời" bên cạnh yêu cầu "chỉ trả JSON"). Đợt 2026-12-15 chia mục và bỏ lặp. Review 12-19 vẫn tìm thấy vài cặp mâu thuẫn.
Bài học: **prompt là mã nguồn**, cũng cần review và cũng có nợ kỹ thuật. Dự án khóa nó bằng golden test: đổi một chữ
là test đỏ, muốn đổi thật thì phải chạy eval.

## 4. Một quyết định trông như thế nào

```json
{
  "step": "Đọc lịch tuần này",
  "note": "Cần biết giờ bận trước khi tìm giờ trống",
  "tool": "mcp__calendar__read_schedule",
  "arguments": {"from_day": "2026-12-21", "to_day": "2026-12-27"},
  "parallel": [],
  "last": false
}
```

| Trường | Ý nghĩa | Vì sao có |
|---|---|---|
| `tool`, `arguments` | việc làm | phần chính |
| `plan` | kế hoạch cho việc nhiều bước | người dùng thấy agent định làm gì |
| `step` | dòng hiện trong chat | tiêu đề do model viết theo đúng yêu cầu |
| `note` | vì sao chọn bước này (kiểu ReAct "thought") | bước sau và "tiếp tục" còn hiểu lý do |
| `last` | đây là lần đọc cuối | bỏ được một lời gọi model chỉ để nói "xong" |
| `parallel` | tối đa 3 lệnh đọc độc lập chạy kèm | bớt thời gian chờ |

## 5. Vòng lặp

Đọc [runtime.py](../../app/core/agent/runtime.py): `run` → `_run` → `_loop`.

```
for step in range(8):
    nếu người dùng bấm Dừng: dừng            # chỉ kiểm giữa các bước
    nếu hết 120 giây hoặc 180.000 token: trả lời từ những gì đã đọc
    decision = decide(context)               # JSON sai thì cho sửa 1 lần
    nếu lặp y hệt bước trước: trả lời luôn hoặc dừng
    kiểm arguments bằng Pydantic
    ask_user  -> hiện thẻ câu hỏi, chờ
    finish    -> viết câu trả lời
    tool nháp -> hiện thẻ duyệt, dừng
    tool đọc  -> chạy, ghi kết quả vào trace
```

### Các vấn đề đã gặp trong vòng lặp

| Triệu chứng | Nguyên nhân | Cách sửa |
|---|---|---|
| Từ bước 7 model "quên" kết quả đầu, đọc lại thì bị chặn là lặp | trace chỉ giữ 6 bước trong khi trần là 8 | giữ tới 20 bước; kết quả cũ gập thành một dòng khi quá 24.000 ký tự |
| Một bản ghi nhớ bị gửi hai lần thì hiện "đã dừng để tránh lặp" dù việc đã xong | chống lặp quá thô | bước lặp mà đã có kết quả thì chuyển sang trả lời |
| 8 lần đọc thành công mà không có câu trả lời | chạm trần bước/token thì bỏ hết | `run_end.at_limit`: vẫn trả lời từ dữ liệu đã đọc, giữ `paused_limit` để "tiếp tục" |
| Sinh viên hỏi "tool báo lỗi gì", model đáp "không thấy lỗi nào" | model viết câu trả lời chỉ nhận các bước có `result` | gửi thêm `failed_calls` |
| Một lần 429 hay một khóa JSON thừa làm hỏng cả lượt | không thử lại | gọi lại chính model đó một lần; JSON sai thì gửi lại lỗi cho sửa |
| Câu hỏi mới phải đọc lại dữ liệu vừa đọc | mỗi câu là một run mới, trace rỗng | `read_cache`: giữ kết quả đọc của các câu trước |
| Bảng điểm model chép lại bị mất cột, đứt giữa dòng | model chép lại dữ liệu dài | `verbatim`: code in nguyên bảng, model chỉ viết phần bổ sung |

Dòng cuối là một nguyên tắc quan trọng: **đừng bắt model chép dữ liệu**; việc code làm chính xác thì để code làm.

## 6. Tool

Một tool là `AgentTool` ([api.py](../../app/core/skills/api.py)) gồm tên, mô tả, khuôn tham số, hàm `run` và vài cờ:

| Cờ | Nghĩa |
|---|---|
| `drafts` | chỉ lập nháp, vòng lặp dừng ở thẻ duyệt |
| `uses_context` | cần giờ của lượt và bộ nhớ tạm `scratch` |
| `verbatim` | hiện nguyên văn kết quả |
| `reusable` | dùng lại được giữa các câu (chỉ cho dữ liệu ít đổi, không bao giờ cho lịch hay điểm) |
| `prefetch` | đọc trước trong lúc model còn đang nghĩ |
| `answer` | tool tự viết câu trả lời (quy chế cần giữ trích dẫn) |

**Mô tả tool là giao diện cho model.** Model chỉ biết tool qua tên, mô tả, schema. Viết mô tả mơ hồ thì model chọn sai.
Đã xảy ra: đổi mô tả sang văn kiểu "Dùng khi…" viết cho agent ngoài làm model chọn lệch sang tool khác, phải giữ lại
mô tả cũ (quyết định D25).

### Lỗi có chủ đích

- `ToolRetry`: "lựa chọn của bạn không được, chọn lại". Ví dụ `slot_id` không có trong kết quả mới nhất.
- `ToolStop`: "không thể tiếp, hỏi người dùng". Ví dụ lịch vừa đổi dưới bản nháp.

## 7. Skill

Skill = hướng dẫn bằng chữ (`skills/<tên>/SKILL.md`) + code (`app/skill_runtime/<tên>/`).

`description` trong SKILL.md có `Dùng khi:` và `Không dùng khi: ... → <skill đúng>`. Dòng "Không dùng khi" quan trọng
không kém: nó giúp model phân biệt "hỏi lịch thi của trường" (quy chế) với "lịch của tôi" (lịch cá nhân).

**Đọc dần khi cần:** prompt chỉ có một câu tóm tắt mỗi skill; cần chi tiết thì gọi `skill_view`. Trong đánh giá, model
gần như không gọi nó mà gọi thẳng tool, cho thấy mô tả tool đã đủ rõ cho phần lớn việc.

**Vấn đề đã gặp:** `skill_view` cắt ở 8000 ký tự; một SKILL.md dài 8840 ký tự bị cụt phần cuối mà không ai biết. Sửa
bằng cách chuyển chi tiết sang `references/` và thêm lint chặn vượt trần.

## 8. Hỏi lại người dùng

Tool `ask_user` hiện thẻ 1–4 câu hỏi (chọn một, chọn nhiều, số, chữ, có/không). Run dừng, câu hỏi lưu trong trạng thái
phiên nên khởi động lại không mất. Câu trả lời được kiểm trong khóa phiên (không còn: 404; đã trả lời: 409; hết hạn:
410; sai dạng: 422). Xem [ask_user.md](../ask_user.md).

## 9. Trí nhớ

| Loại | Là gì | Giải vấn đề gì |
|---|---|---|
| Lượt gần nhất | vài tin cuối | hiểu "cái đó", "thêm một buổi nữa" |
| Bản tóm tắt (nén) | tóm tắt các lượt cũ | hội thoại dài không vượt giới hạn |
| `USER.md` | thông tin về sinh viên | không phải nói lại khóa, ngành |
| `MEMORY.md` | việc đã làm theo chủ đề | "lần trước em đã gửi đơn chưa?" |
| Ghi chú dự án | riêng từng dự án | không lẫn giữa các môn |
| Dreaming | gộp, dọn trí nhớ khi app rảnh | trí nhớ không phình và trùng |

Bản chụp trí nhớ lấy ở **đầu cuộc trò chuyện** và giữ nguyên, để phần prompt không đổi giữa các lượt (được cache).
Ghi chú mới hơn bản chụp được thêm riêng nếu có từ chung với tin nhắn (không tốn lời gọi model).

Việc đã xác nhận và mail đã gửi được **ghi bằng code** ngay, không chờ model "nhớ ra".

## 10. Model

- Người dùng cấu hình danh sách model; có thể chọn riêng cho việc `agent`, `answer`, `ocr`.
- Lỗi tạm thời thì gọi lại một lần, vẫn lỗi thì `ModelFailed`: báo tên model và lý do, lưu vào hội thoại.
- `ModelFailed` là con của `Stopped` (một `BaseException`), nên các `except Exception` không vô tình nuốt mất nó.

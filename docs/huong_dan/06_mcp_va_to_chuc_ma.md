# 06. MCP và tổ chức mã nguồn

[Về mục lục](00_muc_luc.md)

## 1. MCP giải vấn đề gì

Không có chuẩn chung thì mỗi agent phải viết lại cách gọi từng công cụ. MCP quy định: client hỏi `tools/list` để biết có
gì, `tools/call` để gọi. Nhờ đó công cụ viết một lần, cả vòng agent của app lẫn Claude Code đều dùng được.

## 2. Cấu tạo một công cụ

```
mcp_servers/tools/campus/find_place/
├── tool.yaml      khai báo: mô tả, schema vào và ra, thời hạn, chạy ở đâu
├── handler.py     hàm run(arguments, context) -> dict
└── tests/
```

Logic dùng chung nằm ở `mcp_servers/services/`, handler chỉ là lớp mỏng. Xem chi tiết từng dòng ở chương 10.

`runs: local` chạy ngay trong server (chỉ đọc tệp, SQLite); `runs: app` gọi về app ở cổng 8000 vì app giữ cửa sổ Chrome,
phiên Google, chỉ mục trong bộ nhớ. Quy tắc: **một tiến trình ghi mỗi cơ sở dữ liệu**, không chép bí mật sang tiến trình
khác.

## 3. Dây chuyền chạy một lời gọi

`mcp_servers/core/executor.py`:

```
tìm tool -> kiểm kích thước và schema đầu vào -> kiểm công tắc quyền
 -> xin chỗ (giới hạn đồng thời) -> chạy trong thread có thời hạn
 -> kiểm schema đầu ra -> kết quả dài thì lưu ra file -> ghi số đo
```

Mọi lỗi quy về sáu mã (`INVALID_INPUT`, `NOT_FOUND`, `TIMEOUT`, `UPSTREAM_ERROR`, `PERMISSION_DENIED`, `INTERNAL`), mỗi
mã có gợi ý cách xử lý cho agent. Lỗi **nội bộ** không lộ chi tiết ra ngoài, chỉ đưa `request_id` để tra log.

## 4. Đợt chuyển skill sang MCP: bài học tái cấu trúc

Trước: mã nằm lẫn trong thư mục skill (`skills/<skill>/scripts/`) và 13 server nhỏ của một tab MCP cũ. Sau: thư mục skill
chỉ còn chữ, logic đọc ở server MCP, phần chạy trong app ở `app/skill_runtime/`.

Cách làm từng bước, đáng học:

1. Dựng khung server mới, **không đụng cái cũ**.
2. Chuyển từng skill một, mỗi skill một commit, chạy cả bộ test sau mỗi commit.
3. Trước khi chuyển logic, viết **characterization test** ghim kết quả hiện tại, rồi so code mới với code cũ trên mọi ca.
4. Dùng `git mv` để giữ lịch sử, không để file chuyển tiếp.
5. Chỉ gỡ server cũ ở đợt sau, sau khi đánh dấu tag để quay lại được.
6. Ghi quyết định và rủi ro ra tệp ([DECISIONS.md](../../mcp_servers/DECISIONS.md), [RISKS.md](../../mcp_servers/RISKS.md)).

Vấn đề gặp và cách xử lý:

| Vấn đề | Xử lý |
|---|---|
| Server mới có nguy cơ lộ dữ liệu cá nhân rộng hơn cái cũ | công tắc "Cho agent ngoài gọi", mặc định đóng |
| Công tắc đóng thì chính app cũng bị chặn | app sinh khóa ngẫu nhiên mỗi lần chạy, chỉ trao cho server nó mở; so bằng `hmac.compare_digest` |
| Đổi tên tool làm đổi prompt, có thể giảm chất lượng | chạy eval trả phí trước khi nhận |
| Gỡ server cũ làm mất mô tả tool mà prompt đang dùng | chép vào khối `agent_prompt` của `tool.yaml`; prompt giống golden **từng byte** |
| Một phiên làm việc khác đang sửa file dở | chỉ commit phần của mình, giữ nguyên thay đổi của người kia |
| Test chạy đụng cổng 8001 thật | test dùng server trong tiến trình |

Sau đó các công cụ được chia thành server con theo chủ đề, để agent ngoài nối đúng nhóm cần (nay 42 công cụ trong 8
server con).

## 5. Kiến trúc theo tầng

```
composition  app.main, chat.api, registry        (lắp ráp)
skills       app/skill_runtime/*                 (tính năng)
engine       tasks, agent, memory                (bộ máy chung)
platform     settings, pii, http_guard, models   (tiện ích)
contracts    schemas, skills.api                 (kiểu dữ liệu)
```

Mũi tên chỉ đi xuống. `tests/structure/test_architecture_imports.py` đọc mọi lệnh `import` và báo vi phạm; danh sách
ngoại lệ **chỉ được giảm**.

**Vấn đề "lõi cần skill"**: TaskAgent ở engine cần hàm của skill mà không được import skill. Giải pháp: skill nộp
**mixin**, registry gom lại, `bridge.py` đọc lúc chạy (không phải lúc import, để tránh vòng tròn), `_assemble` ghép class
`TaskAgent`. Đây là **đảo ngược phụ thuộc**.

## 6. Giữ mã gọn

| Kỹ thuật | Vấn đề giải |
|---|---|
| Module tối đa 700 dòng, có test | file khổng lồ không ai đọc nổi |
| Giới hạn độ dài `CLAUDE.md`, mỗi vùng một file | tài liệu cho agent viết code không phình |
| Không façade khi chuyển tên | hai đường tới một thứ gây nhầm, mock patch sai chỗ |
| `vulture` tìm code chết, kiểm tay trước khi xóa | đã xóa 13 mục |
| Test chặn nhắc lại lệnh `/` đã bỏ | tài liệu lệch thực tế |
| `lint_skills.py` | SKILL.md ghi tên tool không tồn tại |

## 7. Kiểm thử

Tại 2026-12-22 toàn bộ pytest: 3.689 test đạt.

| Loại | Kiểm gì |
|---|---|
| Đơn vị | một hàm |
| Tích hợp | qua API thật trong tiến trình, model giả |
| Golden | prompt, danh mục, route giống từng byte |
| Cấu trúc | quy tắc kiến trúc |
| Snapshot hợp đồng | `tools/list` không đổi ngoài ý muốn |
| E2E | mỗi tool một lần đúng, một lần lỗi có chủ đích |

Vấn đề thường gặp và cách xử lý:

- **Patch sai chỗ:** `mock.patch` phải nhắm vào **nơi tên được tra cứu**, không phải nơi định nghĩa. Sau khi tách module,
  đây là lỗi hay gặp nhất.
- **Test chạm dữ liệu thật:** `conftest.py` trỏ mọi kho sang thư mục tạm, chặn mạng ngoài máy.
- **Test chập chờn** (phụ thuộc thời gian, `mtime`): chạy riêng thì qua. Chúng làm giảm niềm tin vào bộ test, cần sửa
  chứ không chỉ chạy lại.

**Điểm yếu hiện tại:** không có CI hay git hook, test chỉ chạy khi có người gọi.

## 8. Thêm một công cụ mới

1. `python -m mcp_servers.scripts.new_tool <tool> --server <nhóm> --skill <id>`
2. Điền `tool.yaml`: mô tả nói **khi nào dùng và khi nào không**.
3. Viết logic ở `services/`, `handler.py` mỏng.
4. Viết test trong `tools/<nhóm>/<tool>/tests/`.
5. Thêm dòng vào bảng bước của `SKILL.md`.
6. Chạy `build_skill_map`, `lint_skills.py`, sinh lại snapshot nếu cố ý đổi.

Nếu công cụ có tác động: chỉ được là **bản nháp** (`approval: draft`).

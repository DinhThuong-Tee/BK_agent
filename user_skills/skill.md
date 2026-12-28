# Skill mở rộng của BK-Agent

Các chức năng hệ thống như hỏi đáp, lịch, đăng ký HUST, soạn đơn/email, hồ sơ
học tập, dự án, kết nối và đọc tệp là **skill tích hợp**: mỗi skill một thư mục
trong `skills/` ở gốc repo (`SKILL.md`, `references/`, `scripts/`). Chat tự định
tuyến chúng và hiển thị skill đã dùng. Không tải đè hay giả lập ID của skill tích
hợp bằng một skill ZIP.

Thư mục này (`user_skills/`) chứa skill mở rộng: mỗi thư mục con là một skill,
đi kèm app (như `study-plan`) hoặc tải từ trang `/skills`. Trên trang Skills, nút
«Xem» của một skill mở rộng hiện cây tệp của nó, kể cả mã. Cấu trúc chuẩn:

```text
user_skills/
├── skill.md                 # Hướng dẫn chung của thư viện
├── study-plan/              # Một skill mẫu
│   ├── skill.yaml           # ID, tên, mô tả, điều kiện nạp tài liệu phụ
│   ├── skill.md             # Khi nào dùng, các bước xử lý, file nào cần đọc
│   ├── requirements/        # Quy tắc và ràng buộc chuyên môn
│   ├── context/             # Thông tin nền theo lĩnh vực
│   ├── examples/            # Ví dụ đầu vào và đầu ra mong muốn
│   ├── tools/               # Mã nguồn công cụ mẫu, không bao giờ chạy
│   └── scripts/             # Script Python chạy trong sandbox, mỗi lần bạn cho phép
└── .skills.sqlite3          # Bật/tắt và metadata local; tự tạo khi chạy
```

## Cách dùng

1. Hỏi tự nhiên, ví dụ “Lập kế hoạch ôn thi Giải tích trong 2 tuần”. Agent
   chọn skill qua ngữ nghĩa từ `id`, `name`, `description`, `activation` của
   những skill đang bật. Nếu không khớp rõ, chat/GraphRAG xử lý như trước.
2. Hoặc gọi thủ công `/skill <id> <yêu cầu>`, ví dụ
   `/skill study-plan lập kế hoạch ôn thi 2 tuần`. Lệnh này chỉ gọi skill đã
   publish và đang bật; gói vừa tải lên cần xem/duyệt trước.
3. Chỉ sau khi skill được chọn, BK-Agent mới đọc `skill.md` của skill mở rộng đó.
4. Những file trong `examples/`, `requirements/`, `context/` chỉ được nạp khi
   câu hỏi khớp từ khoá `references[].when` trong `skill.yaml`.
5. Skill mở rộng tạo văn bản tư vấn. Mã trong `tools/` không bao giờ chạy. Script trong `scripts/` chỉ chạy khi
   gói khai báo nó (xem "Script" bên dưới) và bạn bấm «Cho phép một lần» trên thẻ hiện đúng dữ liệu đưa vào.
   Muốn có thao tác mới, hãy tích hợp handler đã kiểm tra vào ứng dụng và đăng ký
   nó như built-in skill; không cấp quyền thực thi cho nội dung ZIP.

Skill dạng ZIP có thể dùng `SKILL.md` viết hoa thay `skill.md`, và có thể bỏ qua
những thư mục phụ chưa cần. Tất cả đường dẫn trong gói là tương đối với thư mục
skill; không dùng đường dẫn tuyệt đối hoặc `..`.

## Script

Một skill có thể kèm script Python để tính toán hay chuyển định dạng. Khai báo trong `skill.yaml`:

```yaml
capabilities: [advisory, script]
scripts:
  - name: tinh-cpa                 # chữ thường, số, gạch ngang
    entry: scripts/tinh_cpa.py
    description: Tính CPA từ danh sách môn và điểm chữ.
    timeout_seconds: 10            # tối đa 30
    input_schema:                  # chỉ: type, properties, required, items, enum, maxLength, maxItems,
      type: object                 # minimum, maximum, additionalProperties, description
      required: [mon]
      properties:
        mon: {type: array, maxItems: 100, items: {type: object}}
```

Script đọc dữ liệu ở `/work/input.json` và in kết quả ra stdout (nên là JSON). Nó chạy trong Python WebAssembly:
chỉ có thư viện chuẩn cùng PyYAML, beautifulsoup4, openpyxl và pypdf (hai cái sau cần bản Python có `zlib`, dựng bằng `scripts/build_sandbox_python.py`; app tự tải bản đã ghim khi cần), không có mạng, không đọc được tệp nào ngoài thư mục của nó, không ghi được tệp, không thấy
biến môi trường của app; tối đa 256 MB RAM, 64 KB đầu ra. Mỗi lần chạy, chat hiện thẻ với tên script, mã hash và đúng
dữ liệu đưa vào; chỉ «Cho phép một lần» mới chạy. Đổi script là phiên bản mới, phải duyệt lại (trang Skills hiện toàn
văn mã và cảnh báo nếu mã có vẻ đọc biến môi trường, dùng mạng, chạy chương trình khác…).
Lần chạy đầu tiên app tải Python WebAssembly (khoảng 15 MB, bản đã ghim SHA-256) vào `data/python-wasi/`.

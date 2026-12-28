# Skill mở rộng của BK-Agent

Các chức năng hệ thống như hỏi đáp, lịch, kế hoạch học tập, đăng ký HUST, soạn đơn/email, hồ sơ
học tập, dự án, kết nối và đọc tệp là **skill tích hợp**: mỗi skill một thư mục
trong `skills/` ở gốc repo (`SKILL.md`, `references/`, `scripts/`). Chat tự định
tuyến chúng và hiển thị skill đã dùng. Không tải đè hay giả lập ID của skill tích
hợp bằng một skill ZIP.

Thư mục này (`user_skills/`) chứa skill mở rộng: mỗi thư mục con là một skill
tải từ trang `/skills`. Trên trang Skills, nút
«Xem» của một skill mở rộng hiện cây tệp của nó, kể cả mã. Cấu trúc chuẩn:

```text
user_skills/
├── skill.md                 # Hướng dẫn chung của thư viện
├── tom-tat-bai-giang/       # Một skill (ví dụ)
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

1. Hỏi tự nhiên, ví dụ “Tóm tắt bài giảng chương 2 giúp mình”. Agent
   chọn skill qua ngữ nghĩa từ `id`, `name`, `description`, `activation` của
   những skill đang bật. Nếu không khớp rõ, chat/GraphRAG xử lý như trước.
2. Hoặc nêu tên skill trong câu, ví dụ “dùng skill tom-tat-bai-giang tóm tắt
   chương 2”. Chỉ skill đã duyệt và đang bật mới được dùng; gói vừa tải lên cần
   xem/duyệt trước.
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

## Thêm skill tải trên mạng (chỉ có `SKILL.md`)

Skill chia sẻ trên GitHub thường chỉ có `SKILL.md`, không có `skill.yaml`. Trang Skills nhận thẳng loại này: chọn ZIP
của thư mục skill, tệp `.skill`, hoặc riêng tệp `SKILL.md`. BK-Agent tự ghi `skill.yaml` từ phần đầu của `SKILL.md`
(cần có `name` và `description`) rồi đưa vào hàng chờ duyệt như mọi gói khác.

- **Được giữ:** `SKILL.md` và tệp dạng chữ (`.md`, `.txt`, `.html`, `.json`, `.csv`) ở mọi thư mục, trừ `scripts/` và `tools/`. Tài liệu mà `SKILL.md` nhắc tới luôn đi
  cùng skill; tài liệu khác chỉ được nạp khi câu hỏi có tên của nó. Mỗi câu hỏi nạp tối đa 5.000 ký tự một tài liệu và
  12.000 ký tự tất cả; tài liệu bị cắt thì model được báo là đã cắt.
- **Script Python** trong `scripts/`: script nào chỉ cần thư viện chuẩn và các thư viện được duyệt (PyYAML, beautifulsoup4, openpyxl, pypdf) thì được giữ và chạy trong sandbox, tối đa 10 script. Khi cần, model
  soạn đúng lệnh (ví dụ `python scripts/total.py data.csv --column score`), chat hiện thẻ, và chỉ «Cho phép một lần» mới chạy. Tệp bạn đính
  kèm trong chat đưa thẳng vào script được; với `.xlsx`, `.pdf`, `.csv`, `.txt` tối đa 8 MB thì script nhận đúng tệp gốc, có tên trên thẻ và chỉ cho
  lần chạy bạn cho phép. Tệp script ghi ra thuộc bốn loại đó có nút «Lưu về máy», bạn tự chọn chỗ lưu. Script cần thư viện khác, mạng hay chương trình khác, và script không phải Python, thì không chạy
  được: trang duyệt ghi từng cái và lý do. Việc nhiều bước chạy được tối đa 5 lần cho một câu hỏi, mỗi lần một thẻ.
- **Bị bỏ:** ảnh, phông chữ, tệp cài đặt của chương trình (`package.json`…) và mọi tệp khác. Trang duyệt ghi tên các tệp này.
- **Dữ liệu trên mạng:** skill không tự lấy được. Hỏi gộp trong một câu, ví dụ «lấy tỷ giá USD hôm nay rồi dùng skill X tính…»: agent gọi MCP server
  ngoài app trước (có thẻ riêng), rồi đưa kết quả cho skill. Lịch, điểm và hồ sơ của bạn không tự động được đưa cho skill.
- **Không có công cụ nào khác:** skill không mở trang web, không dùng terminal hay công cụ mà `SKILL.md` nhắc tới.
- **Bị từ chối:** `SKILL.md` dài quá 16.000 ký tự, tệp quá 2 MB, hoặc ZIP chứa nhiều skill (nén riêng từng thư mục).
- Thêm lại đúng skill cũ thì app báo đã có; nội dung đã đổi thì thành phiên bản kế tiếp và chờ duyệt lại.

Skill trên mạng do người lạ viết: đọc phần hướng dẫn và mã script ở trang duyệt trước khi bấm «Duyệt và bật».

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

Script kiểu dòng lệnh (argparse, `sys.argv`) thì ghi `cli: true` thay cho `input_schema`, và `usage:` liệt kê các tham số cho model; nó chạy ở
thư mục gốc của skill như `python scripts/x.py …`. App tự ghi như vậy cho skill chỉ có `SKILL.md`.

Script thường đọc dữ liệu ở `/work/input.json` và in kết quả ra stdout (nên là JSON). Nó chạy trong Python WebAssembly:
chỉ có thư viện chuẩn cùng PyYAML, beautifulsoup4, openpyxl và pypdf (hai cái sau cần bản Python có `zlib`, dựng bằng `scripts/build_sandbox_python.py`; app tự tải bản đã ghim khi cần), không có mạng, không đọc được tệp nào ngoài thư mục của nó, chỉ ghi được trong thư mục tạm của lần chạy (8 MB, xóa sau khi chạy), không thấy
biến môi trường của app; tối đa 256 MB RAM, 64 KB đầu ra. Mỗi lần chạy, chat hiện thẻ với tên script, mã hash và đúng
dữ liệu đưa vào; chỉ «Cho phép một lần» mới chạy. Đổi script là phiên bản mới, phải duyệt lại (trang Skills hiện toàn
văn mã và cảnh báo nếu mã có vẻ đọc biến môi trường, dùng mạng, chạy chương trình khác…).
Lần chạy đầu tiên app tải Python WebAssembly (khoảng 15 MB, bản đã ghim SHA-256) vào `data/python-wasi/`.

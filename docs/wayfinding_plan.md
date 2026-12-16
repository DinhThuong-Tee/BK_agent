# Skill «Chỉ đường» trong phường Bách Khoa

Kế hoạch chủ dự án duyệt ngày 2026-12-02. Tiến độ ghi ở mục «Skill Chỉ đường» của [bk_agent_progress.md](bk_agent_progress.md).

## Skill làm gì

Sinh viên cho biết phòng hoặc tòa muốn đến, và đang đứng ở đâu: số nhà, một mốc («thư viện», «cổng Parabol», «tòa D9») hoặc một điểm ghim. App trả về:

- một ảnh PNG có nền bản đồ, tuyến đường, điểm đi, điểm đến và ô «Tầng N · phòng X»;
- vài dòng chỉ dẫn, quãng đường và thời gian đi bộ;
- link «Mở trong Google Maps» (chỉ là link, app không gọi Google).

Skill chỉ đọc dữ liệu, không ghi gì ra ngoài, nên không có bước xác nhận.

## Quyết định đã chốt (chủ dự án, 2026-12-02)

1. **Nguồn dữ liệu: OpenStreetMap cho tất cả** (tòa, lối vào, đường, nền, số nhà). Lý do: dễ hơn. Ảnh sơ đồ chính thức trên `ts.hust.edu.vn` (bài «Bản đồ Đại học Bách Khoa Hà Nội») đã trả 404 khi tải ngày 2026-12-02. Chủ dự án duyệt lại vị trí từng tòa trong `config/wayfinding/places.yaml`. Mọi ảnh ghi «© OpenStreetMap contributors» (ODbL).
2. **Phạm vi:** phường Bách Khoa theo ranh giới cũ (trước khi sắp xếp năm 2025). Điểm đi ở ngoài phạm vi: skill nói rõ và chỉ đưa link Google Maps.
3. **Số nhà → tọa độ:** làm offline, không gửi địa chỉ ra ngoài. Tra số nhà có trong OSM; không có thì nội suy theo hai số nhà gần nhất cùng phố hoặc ngõ (cùng chẵn/lẻ). Không có cả tên phố thì hỏi lại. Nominatim dùng chính dữ liệu OSM này nên không chính xác hơn, mà lại đưa địa chỉ của sinh viên ra khỏi máy.
4. **Trong tòa nhà:** chỉ ghi tầng và phòng, không có chỉ dẫn trong nhà.
5. Câu «X ở đâu?» vẫn do Hỏi đáp trả lời. Không tính giờ mở cổng.
6. Không đi qua mô hình hiểu ý định (không đổi golden prompt, không cần eval trả phí). Skill được gọi khi sinh viên hỏi đường bằng lời (route từ khóa, vòng agent).

Chốt thêm sau W5 (chủ dự án, 2026-12-02, theo đề xuất):

7. Không làm tool `find_route` cho vòng agent (giữ quyết định 6).
8. Ảnh trong `data/wayfinding/out/` được dọn bởi `image_cleanup.py` (2026-12-16, thay luật «giữ 200 ảnh mới nhất»): xóa ảnh lâu hơn `WAYFINDING_IMAGE_MAX_DAYS` ngày (mặc định 30) không được mở, và ảnh lâu không mở nhất khi thư mục vượt `WAYFINDING_IMAGE_MAX_MB` MB (mặc định 100); không xóa ảnh mà tin nhắn trong 24 giờ qua còn trỏ tới, ảnh nền để ghim, ảnh vừa vẽ trong 10 phút.
9. «40/12 Tạ Quang Bửu» là nhà 12 trong ngõ 40.
10. Số nhà chỉ ước lượng khi hai số bao quanh cách nhau ≤ 40 (`addresses.MAX_GAP`), hoặc một số gần lệch ≤ 8 (`NEAR_GAP`); xa hơn thì hỏi mốc.
11. Nút «Vị trí của tôi» giữ trong cửa sổ desktop; WebView2 tự hỏi quyền, bị từ chối thì báo và bấm bản đồ.
12. Hai cổng «Trần Đại Nghĩa (phía C1, C2)» và «(phía D3, thư viện)» (cách nhau khoảng 30 m) là một cổng: «Cổng Trần Đại Nghĩa», điểm giữa hai cụm nút cổng OSM, hai cụm là hai lối qua (`entrances`). Còn 5 cổng.
13. «Cổng Tạ Quang Bửu» là cổng ký túc xá B3-B10 (nút OSM n6658352103, giữa B3 và B10): đổi tên thành «Cổng ký túc xá B3-B10», tên cũ giữ làm tên gọi khác. Bốn nút cổng khác dọc phố chưa có tên, vẫn đi qua được.
14. «Cổng ngõ 40 Tạ Quang Bửu» là «Cổng bể bơi Bách Khoa» (cách bể bơi khoảng 47 m); tên cũ giữ làm tên gọi khác. Bể bơi có thêm tên gọi «bể bơi».
15. Cổng Parabol: đúng tên và vị trí. Phố Đại Cồ Việt có **hai cổng** (nút OSM n7984241342, n7984241345, cách nhau 96 m trước C1): «Cổng Đại Cồ Việt (phía C2)» và «(phía HiTech)», tên hướng là tên tạm. Mục chung `kind: gate_group` «Cổng Đại Cồ Việt» (tên gọi khác «cổng chính») cho câu không nói rõ cổng: đi từ cổng cho tuyến ngắn hơn và nói tên cổng đó; không vẽ, không dùng cho «qua cổng».
16. **Vào khuôn viên trường phải qua cổng** (chủ dự án, 2026-12-03, sau ảnh tuyến tới D9 nối thẳng từ phố Trần Đại Nghĩa qua tường). OSM không vẽ tường quanh trường, nên dùng vùng «Đại học Bách khoa Hà Nội» (relation 16092230): những mảnh có nút cổng cách ranh giới ≤ 15 m coi là có tường (4 mảnh: khu C/D, khu B, KTX B3-B10, khu TC và bể bơi; các mảnh không có cổng nào trong OSM như sân vận động, KTX A2 không bị coi là có tường). Một điểm trong mảnh chỉ nối vào lối đi trong mảnh, điểm ngoài chỉ nối vào lối đi ngoài; cổng nối được cả hai phía; nhà theo số nhà luôn ở ngoài. Cạnh đồ thị đi từ ngoài vào sâu hơn 3 m mà không qua nút cổng bị bỏ (6 cạnh, ranh giới OSM lệch vài mét so với đường nội bộ), trừ các lối mở ghi tay `CAMPUS_OPENINGS` trong `scripts/wayfinding_build.py`. Lối mở duy nhất hiện nay: đường nội bộ khu TC từ cổng bể bơi ra góc đông nam (chặn thì TC, Nhà thi đấu, Phòng thí nghiệm Kỹ thuật in không tới được), chờ chủ dự án xác nhận đầu đó có cổng.

## Dữ liệu

| File | Commit | Nội dung |
|---|---|---|
| `data/wayfinding/osm_raw.json` | không (gitignored) | Bản trích OSM thô, tải bằng `scripts/wayfinding_fetch_osm.py` |
| `config/wayfinding/places.yaml` | có | Tòa và mốc: mã, tên gọi khác, tọa độ, lối vào, số tầng, nguồn (OSM id) và trạng thái duyệt |
| `config/wayfinding/graph.json` | có | Đồ thị đi bộ (nút, cạnh, độ dài, tên đường) |
| `config/wayfinding/basemap.json` | có | Hình khối tòa nhà, đường, mặt nước để vẽ nền |
| `config/wayfinding/addresses.json` | có | Số nhà có trong OSM (phố, số, tọa độ) |
| `config/wayfinding/campus.json` | có | Các mảnh của vùng trường có cổng (khuôn viên có tường, quyết định 16), lối mở ghi tay |
| `data/wayfinding/campus_raw.json` | không (gitignored) | Vùng trường OSM relation 16092230, tải bằng `wayfinding_fetch_osm.py [--campus-only]` |

Các file dẫn xuất dựng lại bằng `scripts/wayfinding_build.py`. Ranh giới phường cũ lấy từ lịch sử OSM (`[date:"2025-03-01"]`, relation 11367528, nguồn GADM, đường nét thô) vào `data/wayfinding/old_ward.json`. `scripts/wayfinding_preview.py` vẽ ảnh để duyệt (tòa, lối vào, cổng, tuyến thử).

Ghi nhận khi làm W0 (2026-12-02):

- OSM không đặt tên cổng. Sáu cổng là mục `manual:` trong `places.yaml`, đặt tên theo phố gần nhất; riêng «Cổng Parabol» lấy theo tên điểm buýt trong OSM. Tất cả `reviewed: false`.
- Chỉ 10 tòa có nút lối vào trong OSM. **W1 không được nối tòa vào nút đồ thị gần tâm nhất:** D9 không có lối vào, nút gần nhất nằm sau D9 (khu khác) nên tuyến D9 → C1 dài 874 m thay vì khoảng 450 m. W1 thử nhiều điểm nối quanh viền tòa (hình khối trong `basemap.json`) và chọn tuyến ngắn nhất.
- Số nhà trong phạm vi: 164, phần lớn ở Lê Thanh Nghị, Trần Đại Nghĩa, Tạ Quang Bửu, Đại Cồ Việt, Giải Phóng. Các ngõ hầu như không có số, nên W3 cần nội suy theo phố và hỏi lại.
- `api.openstreetmap.org` không phân giải được trên máy chủ dự án. Overpass công cộng hay báo quá tải, script tự thử lần lượt nhiều mirror.

Ghi nhận khi làm W3 (2026-12-02):

- Số nhà trong OSM thưa (164 số, ngõ gần như không có), nên nội suy chỉ khi hai số bao quanh cách nhau ≤ 40; số xa hơn thì hỏi mốc, không đoán. «40/12 Tạ Quang Bửu» hiểu là nhà 12 trong ngõ 40.
- Ảnh nền để ghim là phép chiếu thẳng lat/lon trong khung `south/west/north/east`, nên trang web đổi điểm bấm ra tọa độ mà không cần thư viện bản đồ.

Ghi nhận khi làm W4, W5 (2026-12-02):

- Route từ khóa (`routing.py`, thứ tự 60, sau mọi route có sẵn) chỉ nhận câu có ý nhờ chỉ đường («chỉ đường», «đường (đi) đến», «đi đến … thế nào», «làm sao để đến», «từ A đi sang B», «đi bộ từ A tới B») **và** đích là mốc của trường, cổng hay mốc có tên. «X ở đâu?» không bao giờ khớp (quyết định 5). Registry trước đây cấm skill `model_invocable=False` có route từ khóa; luật được nới cho route từ khóa (là code, không phải model), vẫn cấm action và dòng prompt.
- «lớp tiếp theo» đọc lịch đã lưu trên máy (TKB đã nhập, lịch cá nhân): buổi sớm nhất có ghi phòng, bắt đầu từ 10 phút trước, trong 7 ngày. Skill khai báo `requires=('study-profile', 'personal-calendar')`.
- 2026-12-08: «giữa các lớp» (`transfers.py`): cặp buổi học liền nhau ở hai tòa mà đi bộ lâu hơn giờ nghỉ; báo khi lịch học đã lưu đổi trong cuộc trò chuyện (`task_transfers.py`, hook `turn_notices`) và khi sinh viên hỏi «chỉ đường giữa các lớp». Lớp đã đăng ký đưa vào lịch nay mang phòng (`room`).
- Không làm tool `find_route` cho vòng agent (quyết định 7): tool đổi danh sách công cụ mà model thấy, tức là đi qua model.
- Dọn ảnh (`image_cleanup.py`, quyết định 8): chạy lúc app khởi động (thread riêng) rồi mỗi giờ trên vòng lặp của worker nhắc lịch (`telegram_calendar.add_background_job`, gắn ở `app/main.py`). «Được mở» là giờ sửa của tệp, đặt lại khi tuyến được vẽ lại hoặc khi `GET /v1/wayfinding/image/{id}` trả ảnh (`render.mark_used`). Ảnh được tin nhắn 24 giờ qua trỏ tới đọc từ receipt của chat (`chat_store.responses_since`); không đọc được kho chat thì lần đó không xóa gì. Ảnh được giữ vẫn tính vào dung lượng, nên thư mục có thể tạm vượt M MB. Thẻ cũ mà ảnh đã bị xóa báo «Không tải được ảnh», chỉ dẫn bằng chữ vẫn còn.

Duyệt mốc của trường (2026-12-02):

- `scripts/wayfinding_review.py page` ghi trang duyệt `data/wayfinding/review/index.html` cho 57 mốc `campus` (trừ mục `gate_group`). Mỗi thẻ có ảnh bản đồ OSM của app quanh mốc, các ô sửa tên, mã tòa, tên gọi khác, số tầng, ghi chú, và lối vào (bấm ảnh để thêm, bấm chấm để bỏ).
- Google Maps chỉ để chủ dự án nhìn đối chiếu (link mở ở tab khác). Điều khoản Google Maps không cho đưa nội dung của họ vào bộ bản đồ khác, nên không chép tọa độ hay tên từ đó; lối vào đặt bằng cách bấm lên ảnh OSM.
- `scripts/wayfinding_review.py apply <file.json> [--dry-run]` áp kết quả. Lối vào đặt tay ghi `kind: manual` và `entrances_manual: true`; khi dựng lại từ OSM, `wayfinding_build.py` giữ chúng cùng các trường sửa tay (thêm `code`).

## Các bước

| Bước | Việc |
|---|---|
| W0 | Thu dữ liệu: trích OSM, dựng `places.yaml`, đồ thị, nền, số nhà. Chủ dự án duyệt vị trí tòa |
| W1 | `app/skill_runtime/wayfinding/`: parser mã phòng, gazetteer, Dijkstra tới lối vào gần nhất, chỉ dẫn bằng chữ; lệnh chỉ đường (nay đã bỏ, hỏi bằng lời) |
| W2 | Vẽ ảnh bằng Pillow, `GET /v1/wayfinding/image/{id}`, `ChatAction` `route_map`, card `RouteMapCard.tsx` |
| W3 | Điểm đi bằng số nhà (tra và nội suy), ghim trên ảnh nền offline, nút «Vị trí của tôi» |
| W4 | Route từ khóa và ca eval trong `evals/routing/`, mục `wayfinding` trong `skills.yaml`, golden catalog |
| W5 | (tùy chọn) «chỉ đường đến lớp tiếp theo» từ TKB; tool `find_route` cho agent (không làm, quyết định 7) |

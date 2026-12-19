---
id: exam-planning
name: exam-planning
title: Kế hoạch ôn thi
description: "Lập kế hoạch ôn thi cuối kỳ: chia giờ ôn nhiều môn trước ngày thi theo giờ trống thật; không dùng để đặt một buổi hẹn đơn lẻ."
---

# Kế hoạch ôn thi

Dùng khi sinh viên muốn kế hoạch ôn thi, lịch ôn cuối kỳ, chia giờ ôn cho nhiều môn, hoặc đang sửa hay đồng ý kế hoạch vừa hiện.

Không dùng khi: đặt một buổi hẹn hay buổi ôn đơn lẻ → skill `personal-calendar`.

## MCP server `mcp_servers`

Client MCP ngoài app gọi `mcp__system__ping` trước; lỗi thì báo server chưa chạy, không làm thay.

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__calendar__read_schedule` | `from_day`, `to_day`, `scope` | Lịch đã lưu, trong đó có buổi thi đã ghi |
| 1 | `mcp__profile__read_graph` | `query` | Môn, tín chỉ, lịch trong hồ sơ học tập |
| 2 | `mcp__calendar__find_free_slots` | `from_day`, `to_day`, `duration_minutes`, `window_start`, `window_end`, `weekdays`, `scope`, `strategy`, `max_minutes_per_day` | Giờ trống, `strategy=spread` |
| 5 | `mcp__calendar__draft_calendar_change` | `operation`, `events` | Client ngoài app, hoặc giờ do sinh viên tự nêu |

Trong chat của app, bước 5 dùng `draft_calendar` (tool của vòng agent, không có trên server).

| error_code | Làm gì |
|---|---|
| `INVALID_INPUT` | Sửa theo `hint`, gọi lại một lần |
| `NOT_FOUND` | Báo không thấy, không đoán |
| `TIMEOUT` | Tool đọc: gọi lại một lần; tool nháp: không |
| `UPSTREAM_ERROR` | App (cổng 8000) chưa chạy: báo sinh viên |
| `PERMISSION_DENIED` | Làm theo `hint`, không tự làm thay |
| `INTERNAL` | Báo lỗi, không gọi lại |

| Script cũ | Tool mới |
|---|---|
| — (skill không có script) | — |

## Bước 1. Thu thập dữ liệu

- Gọi `mcp__calendar__read_schedule` (hôm nay → 30 ngày tới) và `mcp__profile__read_graph` TRƯỚC khi hỏi. Không hỏi điều tool đã trả về. Không tool nào đọc lịch thi cá nhân trên cổng Trường: không thấy ngày thi thì hỏi, không đoán.
- Mỗi môn cần: ngày thi, phần cần ôn (chương/chủ đề), mức nắm bài (yếu / trung bình / tốt), số tín chỉ hoặc độ quan trọng. Cần thêm: số giờ ôn tối đa mỗi ngày, khung giờ không học được.
- Còn thiếu thì hỏi gộp MỘT lần bằng `ask_user`, tối đa 4 câu. Thiếu mức nắm bài: lấy "trung bình" và ghi là giả định.

## Bước 2. Tìm giờ trống

- `mcp__calendar__find_free_slots` với `from_day` = hôm nay, `to_day` = ngày trước ngày thi cuối cùng, `strategy=spread`, `duration_minutes` = độ dài một buổi (45–90, mặc định 90), `max_minutes_per_day` = giờ tối đa mỗi ngày × 60. Không dùng luật "chọn khoảng sớm nhất".
- Một lần tìm tối đa 31 ngày; dài hơn thì lập kế hoạch cho 31 ngày đầu và nói rõ.

## Bước 3. Phân bổ buổi ôn

1. Giờ cần mỗi môn = số phần × giờ/phần (mặc định 1,5) × hệ số mức nắm (yếu 1,5; trung bình 1,0; tốt 0,6) × hệ số tín chỉ (≤ 2 TC: 0,8; 3 TC: 1,0; ≥ 4 TC: 1,2). Làm tròn lên thành số buổi. Giờ này gồm cả ôn lại và tổng ôn.
2. Khả thi khi tổng giờ cần ≤ 80% `usable_minutes`. Không đủ thì DỪNG, chưa xếp buổi nào: nêu giờ cần, giờ trống, mức 80%, số giờ thiếu, và đề xuất giảm phạm vi, tăng giờ/ngày hoặc chọn môn ưu tiên.
3. Môn thi gần hơn, yếu hơn, nhiều tín chỉ hơn: xếp trước và nhiều giờ hơn.
4. Mỗi ngày tối đa 2–3 môn, không quá giờ/ngày đã cho. Không quá 2 buổi liên tiếp cùng một môn, trừ khi chỉ còn môn đó chưa thi.
5. Ôn ngắt quãng: phần đã học ôn lại sau khoảng 1, 3, 7 ngày nếu còn trước ngày thi.
6. Mỗi môn có ít nhất 1 buổi tổng ôn + luyện đề trong 1–3 ngày trước ngày thi của môn đó.
7. Ngày trước ngày thi: chỉ ôn nhẹ môn sắp thi, không học phần mới, không môn khác.
8. Mỗi tuần chừa ít nhất 1 khoảng trống làm buổi bù.
9. Chỉ xếp vào khoảng có trong kết quả bước 2, và trước giờ thi của môn.

## Bước 4. Hiện kế hoạch (CHƯA tạo nháp)

- `finish`; câu trả lời mở đầu đúng dòng `## Kế hoạch ôn thi`, rồi bảng `Ngày | Giờ | Môn | Nội dung cụ thể | Loại`. Nội dung cụ thể, ngắn, ví dụ "chương 1-2, làm 10 bài tập". Loại: học mới / ôn lại / tổng ôn / luyện đề (ôn nhẹ ghi là ôn lại).
- Dưới bảng: tổng giờ mỗi môn, buổi bù, các giả định đã đặt. Cuối cùng hỏi sinh viên muốn sửa gì.
- Sinh viên góp ý: chỉ sửa phần được yêu cầu, giữ nguyên các buổi khác, hiện lại đủ bảng.

## Bước 5. Tạo nháp lịch và lưu

- Chỉ khi sinh viên đồng ý kế hoạch. Gọi lại `mcp__calendar__find_free_slots` với ĐÚNG tham số của bước 2 (`slot_id` chỉ dùng được trong lượt vừa tìm), rồi `draft_calendar` với `sessions`: mỗi buổi `slot_id` (dạng `2027-01-05T19:00`), `title` = "[Môn] – [Nội dung] ([Loại])", `description` nếu cần.
- Một bản tối đa 14 buổi. Nhiều hơn thì chia theo tuần, mỗi lượt một bản; báo có bao nhiêu bản, đang ở bản mấy. Bản trước lưu xong, sinh viên nhắn tiếp thì lập bản sau.
- Buổi ở giờ sinh viên tự nêu, không có trong kết quả tìm: `mcp__calendar__draft_calendar_change` (`operation=add`, mỗi mục trong `events` có `title`, `notes`, `day`, `start`, `end`). Client ngoài app dùng tool này cho mọi buổi.
- Không tool nào tự lưu: lịch chỉ lưu khi sinh viên bấm «Cho phép một lần» trên thẻ. Không nói đã lưu khi chưa có biên nhận.

## Ví dụ: 3 môn, thi trong 14 ngày

Đầu vào (minh họa): hôm nay T2 04/01/2027, ôn 19:00–22:00, tối đa 3 giờ/ngày; tối T4 06/01 và 13/01 có lịch họp. Xác suất: 4 chương, trung bình (giả định), 3 TC, thi 12/01. Vật lý: 5 chương, tốt, 3 TC, thi 15/01. Giải tích: 4 chương, yếu, 4 TC, thi 18/01.

Giờ trống 04/01–17/01, buổi 90 phút: `usable_minutes` = 2160 (36 giờ), 80% là 28,8. Giờ cần: Xác suất 4×1,5 = 6 (4 buổi); Vật lý 5×1,5×0,6 = 4,5 (3 buổi); Giải tích 4×1,5×1,5×1,2 = 10,8 (8 buổi). Tổng 21,3: khả thi.

| Ngày | Giờ | Môn | Nội dung cụ thể | Loại |
|---|---|---|---|---|
| T2 04/01 | 19:00–20:30 | Xác suất | chương 1-2, 10 bài tập | học mới |
| T3 05/01 | 19:00–20:30 | Giải tích | chương 1, 10 bài tập | học mới |
| T5 07/01 | 19:00–20:30 | Xác suất | chương 3-4, nhắc lại 1-2 | học mới |
| T6 08/01 | 19:00–20:30 | Giải tích | chương 2, 10 bài tập | học mới |
| T6 08/01 | 20:30–22:00 | Vật lý | chương 1-5, tóm tắt công thức | học mới |
| T7 09/01 | 19:00–20:30 | Giải tích | chương 1-2, chữa bài sai | ôn lại |
| CN 10/01 | 19:00–20:30 | Xác suất | chương 1-4, 1 đề | tổng ôn |
| CN 10/01 | 20:30–22:00 | Giải tích | chương 3, 10 bài tập | học mới |
| T2 11/01 | 19:00–20:30 | Xác suất | công thức, bài sai | ôn lại |
| T3 12/01 | 19:00–20:30 | Vật lý | chương 1-5, 1 đề | tổng ôn |
| T3 12/01 | 20:30–22:00 | Giải tích | chương 4, 10 bài tập | học mới |
| T5 14/01 | 19:00–20:30 | Vật lý | công thức, bài sai | ôn lại |
| T6 15/01 | 19:00–20:30 | Giải tích | chương 3-4, chữa bài sai | ôn lại |
| T7 16/01 | 19:00–20:30 | Giải tích | chương 1-4, 2 đề | tổng ôn |
| CN 17/01 | 19:00–20:30 | Giải tích | công thức, bài sai | ôn lại |

Buổi bù: T7 09/01 và T7 16/01, 20:30–22:00. 15 buổi vượt 14 nên chia 2 bản nháp. `slot_id` và `title` của từng buổi:

Bản 1 (04/01–10/01):
- `2027-01-04T19:00` Xác suất – chương 1-2, 10 bài tập (học mới)
- `2027-01-05T19:00` Giải tích – chương 1, 10 bài tập (học mới)
- `2027-01-07T19:00` Xác suất – chương 3-4, nhắc lại 1-2 (học mới)
- `2027-01-08T19:00` Giải tích – chương 2, 10 bài tập (học mới)
- `2027-01-08T20:30` Vật lý – chương 1-5, tóm tắt công thức (học mới)
- `2027-01-09T19:00` Giải tích – chương 1-2, chữa bài sai (ôn lại)
- `2027-01-10T19:00` Xác suất – chương 1-4, 1 đề (tổng ôn)
- `2027-01-10T20:30` Giải tích – chương 3, 10 bài tập (học mới)

Bản 2 (11/01–17/01), sau khi bản 1 đã lưu:
- `2027-01-11T19:00` Xác suất – công thức, bài sai (ôn lại)
- `2027-01-12T19:00` Vật lý – chương 1-5, 1 đề (tổng ôn)
- `2027-01-12T20:30` Giải tích – chương 4, 10 bài tập (học mới)
- `2027-01-14T19:00` Vật lý – công thức, bài sai (ôn lại)
- `2027-01-15T19:00` Giải tích – chương 3-4, chữa bài sai (ôn lại)
- `2027-01-16T19:00` Giải tích – chương 1-4, 2 đề (tổng ôn)
- `2027-01-17T19:00` Giải tích – công thức, bài sai (ôn lại)

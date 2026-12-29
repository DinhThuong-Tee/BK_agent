---
id: study-plan
name: study-plan
title: Lập kế hoạch học tập
description: "Lập kế hoạch học hay tự học theo mục tiêu, thời hạn và giờ rảnh; không dùng khi ôn cho một kỳ thi đã có ngày thi."
---

# Lập kế hoạch học tập

Dùng khi sinh viên muốn kế hoạch học hay tự học cho một mục tiêu (học hết một phần, học lại kiến thức nền, học một kỹ năng), chia mục tiêu học phần thành các bước nhỏ, chia giờ tự học hằng tuần, hoặc đang sửa hay đồng ý kế hoạch học vừa hiện.

Không dùng khi:
- ôn cho môn có ngày thi, chia giờ ôn trước kỳ thi → skill `exam-planning`;
- đặt một buổi học hay buổi hẹn đơn lẻ → skill `personal-calendar`;
- chọn lớp, xếp thời khóa biểu của kỳ → skill `academic-registration`.

## MCP server `mcp_servers`

Client MCP ngoài app gọi `mcp__system__ping` trước; lỗi thì báo server chưa chạy, không làm thay.

| Bước | Tool | Tham số | Khi nào |
|---|---|---|---|
| 1 | `mcp__calendar__read_schedule` | `from_day`, `to_day`, `scope` | Lịch đã lưu, để biết sinh viên bận gì |
| 1 | `mcp__profile__read_graph` | `query` | Mục tiêu gắn với học phần: môn, tín chỉ, lịch trong hồ sơ |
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

## Bước 1. Thu thập dữ liệu

- Gọi `mcp__calendar__read_schedule` (hôm nay → hạn chót, tối đa 31 ngày) TRƯỚC khi hỏi; mục tiêu gắn với học phần thì gọi thêm `mcp__profile__read_graph`. Không hỏi điều sinh viên đã nói hay tool đã trả về.
- Cần: mục tiêu (học xong làm được gì), thời hạn hoặc số tuần, các phần phải học, giờ rảnh, phần nào ưu tiên.
- Thiếu mục tiêu hoặc thời hạn: hỏi gộp MỘT lần bằng `ask_user`, tối đa 4 câu. Thiếu điều khác thì đặt giả định và ghi ra. Không đoán điểm, ngày thi hay hạn nộp.
- Sinh viên cho biết ngày thi của môn: chuyển sang skill `exam-planning`.

## Bước 2. Tìm giờ trống

- `mcp__calendar__find_free_slots` với `from_day` = hôm nay (hoặc ngày sinh viên muốn bắt đầu), `to_day` = hạn chót, `strategy=spread`, `duration_minutes` = độ dài một buổi (45–90, mặc định 60), `max_minutes_per_day` = 120 nếu sinh viên không nói khác. Không dùng luật "chọn khoảng sớm nhất".
- Sinh viên đã nói giờ rảnh ("mỗi tối 90 phút", "chỉ T3, T5"): đưa vào `window_start`, `window_end`, `weekdays`, `duration_minutes`; chỉ xếp trong các giờ đó.
- Một lần tìm tối đa 31 ngày. Dài hơn: xếp giờ cho 31 ngày đầu, phần sau chỉ ghi mục tiêu từng tuần và nói rõ.
- Sinh viên chỉ cần khung theo tuần, không cần giờ cụ thể: bỏ bước này.

## Bước 3. Chia mục tiêu thành buổi

1. Chia mục tiêu thành các phần theo thứ tự kiến thức: phần nền trước, phần dùng tới nó sau; phần ưu tiên được nhiều buổi hơn.
2. Mỗi buổi một việc cụ thể, có kết quả tự kiểm tra được ("giải đúng 8/10 bài", "viết lại định lý không nhìn sách"), không ghi chung chung "học chương 1".
3. Phần đã học được nhắc lại sau khoảng 1 tuần; cuối mỗi tuần có một buổi ôn lại hoặc chữa bài sai.
4. Tổng giờ xếp ≤ 80% giờ trống. Không đủ thì DỪNG, chưa xếp buổi nào: nêu giờ cần, giờ trống, số giờ thiếu, và đề xuất giảm phạm vi, lùi hạn hoặc tăng giờ mỗi tuần.
5. MỖI tuần có đúng một buổi dự phòng, đặt SAU mọi buổi học của tuần đó, và ít nhất một ngày nghỉ (trừ khi sinh viên muốn học mỗi ngày). Rảnh cả tuần thì: học T2–T6, dự phòng T7, nghỉ CN. Tính trước số buổi học tối đa mỗi tuần = số khoảng trống của tuần − 1 buổi dự phòng − 1 ngày nghỉ nếu cả 7 ngày đều có khoảng trống, rồi mới chia việc. Không dồn các buổi dự phòng vào cuối kế hoạch.
6. Chỉ xếp vào khoảng có trong kết quả bước 2.

## Bước 4. Hiện kế hoạch (CHƯA tạo nháp)

- `finish`; câu trả lời mở đầu đúng dòng `## Kế hoạch học tập`, rồi bảng `Ngày | Giờ | Phần | Việc làm | Tự kiểm tra`. Buổi dự phòng là một dòng trong bảng, ở đúng ngày giờ của nó, cột Phần ghi "Dự phòng", Việc làm ghi "bù buổi lỡ hoặc phần còn yếu". Khung theo tuần thì bảng `Tuần | Mục tiêu | Việc làm | Tự kiểm tra`.
- Cột Ngày chép từ `day` của khoảng trống (2027-01-01 → `T6 01/01`), không tự tính. Trước khi viết, kiểm từng tuần: có đúng một dòng dự phòng, đứng sau các buổi học.
- Dưới bảng: tổng giờ học (không tính buổi dự phòng), các giả định đã đặt (tách khỏi điều sinh viên đã nói). Cuối cùng hỏi sinh viên muốn sửa gì.
- Sinh viên góp ý: chỉ sửa phần được yêu cầu, giữ nguyên các buổi khác, hiện lại đủ bảng theo thứ tự ngày.
- Dời buổi sang ngày hay giờ khác thì tìm lại một lần với đúng tham số của bước 2 và `weekdays` để trống, để thấy đủ mọi ngày trong tuần. Không tìm riêng một thứ: kết quả lọc theo thứ không nói gì về các thứ khác, và giờ đang có trong bảng vừa hiện vẫn là giờ trống.
- Yêu cầu sửa chiếm chỗ của buổi dự phòng (dồn T6 sang T7, mà T7 đang là dự phòng): mỗi ngày giờ chỉ chứa MỘT buổi, nên buổi học lấy T7 còn buổi dự phòng của tuần đó sang khoảng trống khác sau các buổi học, thường là CN. Mỗi tuần thành: `T7 09/01 | … | Ôn tuần 2`, rồi `CN 10/01 | … | Dự phòng`. Nói rõ đã dời dự phòng và tuần không còn ngày nghỉ. Không còn khoảng nào: viết thẳng "các tuần này không còn buổi dự phòng", hỏi có muốn bớt một buổi học không.
- Trước khi viết bảng đã sửa, kiểm từng tuần: không có hai dòng cùng ngày giờ, còn dòng "Dự phòng" hay không. Chỉ viết MỘT bảng, và lời giải thích phải khớp với bảng đó.
- Không nêu tín chỉ, điều kiện học phần hay quy chế từ trí nhớ: sinh viên hỏi điều đó thì là việc của skill `student-qa`.

## Bước 5. Tạo nháp lịch và lưu

- Chỉ khi sinh viên đồng ý và muốn đưa vào lịch. Gọi lại `mcp__calendar__find_free_slots` với ĐÚNG tham số của bước 2 (`slot_id` chỉ dùng được trong lượt vừa tìm), rồi `draft_calendar` với `sessions`: mỗi buổi `slot_id` (dạng `2027-01-05T19:00`), `title` = "[Phần] – [Việc làm]", `description` nếu cần. Buổi dự phòng chỉ đưa vào nháp khi sinh viên muốn giữ chỗ.
- Một bản tối đa 14 buổi. Nhiều hơn thì chia theo tuần trọn vẹn, mỗi lượt một bản; thẻ tự ghi còn mấy buổi chưa lập. Bản trước lưu xong, sinh viên nhắn tiếp thì lập bản sau.
- Buổi ở giờ sinh viên tự nêu, không có trong kết quả tìm: `mcp__calendar__draft_calendar_change` (`operation=add`, mỗi mục trong `events` có `title`, `notes`, `day`, `start`, `end`). Client ngoài app dùng tool này cho mọi buổi.
- Không tool nào tự lưu: lịch chỉ lưu khi sinh viên bấm «Cho phép một lần» trên thẻ. Không nói đã lưu khi chưa có biên nhận.

## Ví dụ: học lại đạo hàm và tích phân trong 2 tuần

Đầu vào (minh họa): hôm nay T2 04/01/2027, rảnh 20:00–21:30 các tối T2, T4, T6. Hai tuần có 6 khoảng, 9 giờ; 80% là 7,2 giờ nên xếp 4 buổi (6 giờ), chừa 1 buổi dự phòng mỗi tuần.

| Ngày | Giờ | Phần | Việc làm | Tự kiểm tra |
|---|---|---|---|---|
| T2 04/01 | 20:00–21:30 | Đạo hàm | quy tắc tính, 15 bài cơ bản | đúng 12/15 bài |
| T4 06/01 | 20:00–21:30 | Đạo hàm | hàm hợp, chữa bài sai buổi trước | giải lại hết bài sai, không nhìn lời giải |
| T6 08/01 | 20:00–21:30 | Dự phòng | bù buổi lỡ hoặc phần còn yếu | — |
| T2 11/01 | 20:00–21:30 | Tích phân | nhắc lại đạo hàm 15 phút, đổi biến | đúng 8/10 bài |
| T4 13/01 | 20:00–21:30 | Tích phân | từng phần, 1 đề ngắn cả hai phần | đề đạt 7/10 |
| T6 15/01 | 20:00–21:30 | Dự phòng | bù buổi lỡ hoặc phần còn yếu | — |

Tổng 6 giờ học, 2 buổi dự phòng. Giả định: đã học hai phần này một lần, chỉ cần học lại.

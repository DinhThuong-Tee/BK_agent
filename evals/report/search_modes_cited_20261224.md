# Chạy thật local và global khi đã có trích dẫn (2026-12-24)

5 câu như `search_modes_20261223.md`, ép chế độ, global level 0, commit `4c9ccec`. Local và global chạy song song hai tiến trình nên thời gian có thể hơi cao. Không có giám khảo chấm; đã đối chiếu tự động con số, ngày và số Điều trong câu trả lời với các đoạn văn bản đưa cho model (chỉ kiểm có mặt, không kiểm dùng đúng ngữ cảnh).

Kết quả:

- 10/10 lượt có trích dẫn (7–12); mọi con số, ngày, số Điều trong câu trả lời đều có trong các đoạn văn bản.
- Mốc bảo lưu "tối đa 2 năm liên tục" không còn được nêu như quy định, nhưng local câu 2 vẫn nhắc tới nó để nói là không có nguồn; local câu 1 cũng nhắc "bản tổng hợp GraphRAG".
- Local câu 2 chép sai một link (`thu-thuc` thay vì `thu-tuc`); link đó không nằm trong danh sách nguồn.

| Chế độ | Câu | Tìm (s) | Tổng (s) | Trích dẫn |
|---|---|---|---|---|
| local | 1 | 27.5 | 40.2 | 12 |
| local | 2 | 17.5 | 24.4 | 7 |
| local | 3 | 28.6 | 37.2 | 10 |
| local | 4 | 22.3 | 29.2 | 10 |
| local | 5 | 21.6 | 28.6 | 10 |
| global | 1 | 48.5 | 61.0 | 12 |
| global | 2 | 27.3 | 35.6 | 10 |
| global | 3 | 45.0 | 56.0 | 12 |
| global | 4 | 26.7 | 36.0 | 10 |
| global | 5 | 29.7 | 36.6 | 12 |

Trung vị local: 29.2 s (24.4–40.2).

Trung vị global: 36.6 s (35.6–61.0).

## local · câu 1. Tổng quan các quy định về học bổng

> Có hai quy định học bổng chính thức trong ngữ cảnh: **Học bổng khuyến khích học tập (KKHT) 2023** và **Học bổng Trần Đại Nghĩa 2026**. Dưới đây là các mối liên hệ mà nguồn ghi:
>
> **1. Đầu mối chung — Ban Công tác Sinh viên**
> Theo Sổ tay CTSV (Liên hệ, giải đáp thắc mắc), Ban CTSV giải quyết hồ sơ, quy trình thủ tục xét cấp, điều kiện xét cấp và chi trả cho cả học bổng KKHT, Trần Đại Nghĩa, học bổng tài trợ, trao đổi, gắn kết quê hương… — địa chỉ Phòng 101–104 nhà C1, email ctsv@hust.edu.vn. Điều 12 Quy định Trần Đại Nghĩa 2026 cũng xác định Ban CTSV là đơn vị đầu mối tiếp nhận và chủ trì thẩm định hồ sơ.
>
> **2. Học bổng KKHT 2023 (đại học chính quy văn bằng thứ nhất, mọi khóa đang học)**
> - Điều 4 khoản 1: dùng kết quả học tập và rèn luyện của học kỳ liền trước để xét cấp cho học kỳ sau.
> - Điều 4 khoản 2: xét theo khóa, ngành, thứ tự loại A → C, GPA cao xuống thấp đến khi hết quỹ; GPA bằng nhau thì ưu tiên điểm rèn luyện cao hơn.
> - Điều 4 khoản 3: các trường hợp không được xét — bị kỷ luật từ khiển trách trở lên; đăng ký dưới 15 tín chỉ ở học kỳ lấy điểm xét (trừ HK1 năm thứ nhất); dưới 6 tín chỉ ở học kỳ cấp học bổng; học quá thời gian kế hoạch chuẩn; học chương trình do trường đối tác nước ngoài cấp một văn bằng tốt nghiệp duy nhất.
>
> **3. Học bổng Trần Đại Nghĩa 2026 (đại học, thạc sĩ, tiến sĩ; mọi khóa đang học)**
> - Điều 4: các khoản đóng góp là tự nguyện, không vì lợi nhuận; xét cấp công khai, minh bạch.
> - Điều 7 khoản 1: xét cấp theo học kỳ với các trường hợp tại Điều 5; xét theo học kỳ và cấp theo năm học với các trường hợp tại Điều 6.
> - Điều 7 khoản 2–5: không xét cấp nếu không đăng ký học tập tại thời điểm xét; đang bị kỷ luật từ cảnh cáo trở lên; đã nhận học bổng khác bằng tiền mặt từ nguồn của Đại học/ngân sách/nhà tài trợ qua Đại học với giá trị trên 10 triệu đồng trong học kỳ xét (sinh viên) hoặc trên 20 triệu đồng trong năm học xét (học viên cao học, nghiên cứu sinh); đối tượng khoản 1–2 Điều 5 đã được miễn 100% học phí.
> - Điều 7 khoản 6: nếu quỹ không đủ, Hội đồng ưu tiên theo mức độ khó khăn, hoàn cảnh đặc biệt, sau đó xét kết quả học tập, rèn luyện.
> - Điều 8: mức học bổng — đối tượng khoản 1 và khoản 2 Điều 5 có 2 mức 50% và 100% học phí; đối tượng khoản 3 Điều 5 bằng 100% học phí; đối tượng Điều 6 có 2 mức 50 triệu và 25 triệu đồng/năm học.
> - Điều 9 khoản 4: nộp hồ sơ trong 7 tuần đầu mỗi học kỳ, kế hoạch chi tiết thông báo trên ctt.hust.edu.vn.
> - Điều 13: Hội đồng xét cấp do Giám đốc đại học thành lập, Chủ tịch là Phó Giám đốc phụ trách công tác sinh viên, Thường trực là Trưởng ban CTSV.
>
> **4. Đợt xét HK 2026.1 (chỉ K67–K71) — đã hết hạn**
> Thông báo xét học bổng Trần Đại Nghĩa học kỳ 2026.1: đăng ký trên eHUST hoặc qldt.hust.edu.vn mục học bổng, nộp hồ sơ giấy tại phòng 102 nhà C1 trước 16h30 thứ Sáu 09/10/2026; kết quả công bố vào tuần 10 của học kỳ. Mốc này đã qua; ngữ cảnh chưa có thông báo đợt tiếp theo.
>
> **5. Các học bổng khác** — theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc): học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học. Nên xác nhận lại với Ban CTSV.
>
> Lưu ý: quỹ 8% học phí và 3 mức A/B/C của KKHT chỉ có trong bản tổng hợp GraphRAG, không thấy trong các đoạn văn bản chính thức ở trên — mình không nêu như quy định.

Trích dẫn:

- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_10.md` · Điều 12 — Quy định học bổng Trần Đại Nghĩa 2026: Trách nhiệm của các đơn vị liên quan
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_02.md` · Điều 1 — Quy định học bổng khuyến khích học tập 2023: Phạm vi điều chỉnh và đối tượng áp dụng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_04.md` · Điều 4 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc hoạt động
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_07.md` · Điều 8 — Quy định học bổng Trần Đại Nghĩa 2026: Mức Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_01.md` · Quyết định ban hành, Điều 1 — Quy định học bổng khuyến khích học tập 2023: Ban hành Quy định xét cấp học bổng KKHT
- `kb_17_don_vi_lien_he__hd-lien-he-don-vi-2026_03.md` · Ban Công tác Sinh viên: liên hệ và các thủ tục giải quyết — Liên hệ, giải đáp thắc mắc (sổ tay CTSV)
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_05.md` · Điều 4 — Quy định học bổng khuyến khích học tập 2023: Nguyên tắc xét cấp học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_12.md` · Điều 13 — Quy định học bổng Trần Đại Nghĩa 2026: Hội đồng xét, cấp Học bổng Trần Đại Nghĩa, hỗ trợ lãi suất vay vốn ngân hàng
- `kb_12_hoc_bong__thamkhao_01.md` · 4. Các học bổng khác
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_09.md` · Điều 9 — Quy định học bổng Trần Đại Nghĩa 2026: Hồ sơ đăng ký xét, cấp Học bổng (tiếp — khoản 4–5)
- `kb_12_hoc_bong__tb-hoc-bong-tdn-20261-bv51636-2026_05.md` · Đăng ký trên eHUST/qldt, nộp hồ sơ giấy và thời gian công bố kết quả học kỳ 2026.1 — Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636)

## local · câu 2. Điều kiện bảo lưu là gì?

> Điều kiện bảo lưu (nghỉ học tạm thời) theo tài liệu tổng hợp tham khảo — chưa đối chiếu văn bản gốc của Trường — là: có **lý do chính đáng** (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và **có minh chứng** kèm theo.
>
> Vài điểm liên quan mà nguồn nêu:
>
> - **Nơi nộp:** đơn + minh chứng gửi Ban Đào tạo, phòng 109 nhà C1 (theo hướng dẫn thủ tục Ban Đào tạo cập nhật 17/10/2026); email chuyên viên tiếp nhận: hue.nguyenkim@hust.edu.vn.
> - **Công nợ:** hướng dẫn 2026 nêu cần hoàn thành công nợ học phí trước khi nộp đơn.
> - **Lý do sức khỏe:** đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và gửi kèm ảnh giấy tờ của cơ sở y tế nơi điều trị/khám bệnh; mang bệnh án khi tới xin xác nhận. Giấy tờ y tế là riêng tư, bạn chỉ cần nộp cho Trung tâm Y tế, không cần tải lên đây.
> - **Chương trình ĐH TROY:** cần liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) để xác nhận trước khi nộp đơn.
> - **Mẫu đơn:** tải ở mục thủ tục "Xin nghỉ học dài hạn (bảo lưu)" — dòng TT 23 trong bảng tại [Sổ tay CTSV – Ban Đào tạo hướng dẫn thủ tục, biểu mẫu](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-thuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> - **Sau khi được duyệt:** xem số quyết định trong mục Hồ sơ SV trên cổng ctt.hust.edu.vn. Khi quay lại học phải làm thủ tục tiếp nhận trở lại đúng lịch của học kỳ mục tiêu.
>
> Lưu ý: mốc "bảo lưu tối đa 2 năm liên tục" chỉ xuất hiện trong bản tổng hợp tự động, không có trong đoạn nguồn nào, nên mình không dùng làm căn cứ. Bạn nên xác nhận điều kiện và thời hạn bảo lưu với Ban Đào tạo (chuyên viên Nguyễn Kim Huệ) trước khi nộp.

Trích dẫn:

- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Điều kiện
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Lịch tiếp nhận trở lại học (ví dụ)
- `kb_05_bao_luu_thoi_hoc__thamkhao_03.md` · 3. Nghỉ học dài hạn (bảo lưu) và tiếp nhận học trở lại
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_13.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_14.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV) (tiếp)
- `kb_05_bao_luu_thoi_hoc__thamkhao_02.md` · 2. Thôi học / Thủ tục

## local · câu 3. So sánh bảo lưu và thôi học

> **Khác biệt cốt lõi: bảo lưu là tạm dừng học và có thể quay lại, còn thôi học là chấm dứt hẳn — đã có quyết định thôi học thì không được tiếp nhận trở lại.**
>
> Cụ thể theo từng điểm:
>
> **Bản chất**
> - Bảo lưu (nghỉ học tạm thời): tạm dừng học theo quyết định được chấp thuận, sinh viên vẫn phải theo dõi thời hạn và làm thủ tục trở lại.
> - Thôi học: chấm dứt quá trình học tại trường. Điều 16 khoản 5 QĐ 5445/QĐ-ĐHBK ghi rõ: sinh viên đã có quyết định cho thôi học **không được tiếp nhận trở lại**.
>
> **Lý do / điều kiện**
> - Bảo lưu: cần lý do chính đáng (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và có minh chứng.
> - Thôi học: gồm tự nguyện (Điều 16 khoản 5 — sinh viên thấy không đủ điều kiện hoặc không muốn tiếp tục học thì làm đơn đề nghị thôi học và được xem xét) và bị buộc thôi học.
>
> **Học phần và học phí khi nghỉ**
> - Điều 16 khoản 4 QĐ 5445/QĐ-ĐHBK: khi chế độ nghỉ tạm thời có hiệu lực, các học phần đã đăng ký trong học kỳ bị hủy và tính học phí theo khoản 4 Điều 9; trừ các trường hợp tại điểm b, điểm c khoản 2 Điều 16 thì do Giám đốc ĐHBK Hà Nội quyết định việc tính học phí.
>
> **Thủ tục và nơi nộp**
> - Bảo lưu: nộp đơn + minh chứng tại Ban Đào tạo, phòng 109 nhà C1; đầu mối chuyên viên Nguyễn Kim Huệ (hue.nguyenkim@hust.edu.vn). Nếu nghỉ vì lý do sức khỏe, đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và gửi kèm giấy tờ minh chứng của cơ sở y tế. Cần hoàn thành công nợ học phí trước khi nộp đơn. Mẫu đơn có ở mục 23 — [Nghỉ học] trên [Sổ tay CTSV – thủ tục Ban Đào tạo](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> - Thôi học: nộp đơn tại Ban Đào tạo (phòng 109 nhà C1), phải thanh toán hết công nợ trước khi nhận quyết định, sau đó nhận quyết định và làm thủ tục tại Ban Công tác Sinh viên.
>
> **Sau khi được chấp thuận**
> - Bảo lưu: phải làm thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu; không tự động được xếp lớp chỉ vì hết thời gian bảo lưu. Mốc nộp đơn theo hướng dẫn đợt hiện hành, cần kiểm tra kế hoạch của học kỳ mục tiêu.
> - Thôi học: việc nhận hồ sơ/giấy tờ có thể phụ thuộc hoàn tất công nợ và thanh toán ra trường.
>
> Lưu ý về nguồn: phần điều kiện bảo lưu, các trường hợp buộc thôi học và thủ tục nộp đơn hiện lấy từ tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc — nên xác nhận lại với Ban Đào tạo trước khi nộp. Riêng Điều 16 QĐ 5445/QĐ-ĐHBK (hiệu lực từ HK1 2025-2026) là văn bản chính thức.

Trích dẫn:

- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Điều kiện
- `kb_05_bao_luu_thoi_hoc__thamkhao_03.md` · 3. Nghỉ học dài hạn (bảo lưu) và tiếp nhận học trở lại
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục
- `kb_05_bao_luu_thoi_hoc__qd5445-2025_02.md` · Điều 16 — QĐ 5445/QĐ-ĐHBK: Nghỉ học tạm thời và tự nguyện thôi học (tiếp — khoản 4–5)
- `kb_05_bao_luu_thoi_hoc__thamkhao_02.md` · Phân biệt ba trạng thái
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_13.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)
- `kb_05_bao_luu_thoi_hoc__thamkhao_04.md` · 7. Checklist trước khi nộp đơn bảo lưu hoặc xin trở lại học
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 2. Thôi học / Các trường hợp
- `kb_05_bao_luu_thoi_hoc__thamkhao_02.md` · 2. Thôi học / Thủ tục
- `kb_05_bao_luu_thoi_hoc__thamkhao_03.md` · Checklist hồ sơ bảo lưu

## local · câu 4. Mối quan hệ giữa cảnh báo học tập và học bổng

> Các nguồn hiện có **không ghi mối liên hệ trực tiếp nào giữa cảnh báo học tập và việc xét học bổng** — không có điều khoản nào nói bị cảnh báo thì mất học bổng hay bị loại khỏi xét. Cụ thể:
>
> - **Điều 19 QĐ 5445/QĐ-ĐHBK** chỉ nói cảnh báo học tập dẫn tới hạn chế khối lượng học tập (từ mức 2 trở lên: tối đa 14 TC với CTĐT chuẩn, 18 TC với ELITECH/hợp tác quốc tế, tối thiểu 8 TC) và buộc thôi học khi bị cảnh báo mức 3 lần thứ hai liên tiếp — không nhắc gì đến học bổng.
> - **Điều 4 Quy định học bổng khuyến khích học tập 2023** liệt kê các trường hợp không được xét cấp: bị kỷ luật từ khiển trách trở lên, đăng ký ít hơn 15 TC ở kỳ lấy điểm xét (trừ HK1 năm thứ nhất), ít hơn 6 TC ở kỳ cấp, học quá thời gian chuẩn, học chương trình đối tác nước ngoài cấp một văn bằng duy nhất. **Cảnh báo học tập không nằm trong danh sách này.**
> - **Điều 7 Quy định học bổng Trần Đại Nghĩa 2026** cũng chỉ loại trừ người không đăng ký học tập tại thời điểm xét, đang bị kỷ luật từ cảnh cáo trở lên, đã nhận học bổng khác vượt mức tiền quy định, hoặc đã được miễn 100% học phí — không nêu cảnh báo học tập.
>
> Điểm gián tiếp duy nhất: cả hai đều dựa trên kết quả học tập, và **kết quả rèn luyện** được dùng khi xét học bổng (Điều 24 QĐ 10370/QĐ-ĐHBK; Điều 7 Quy định đánh giá rèn luyện 2026). Nếu bạn cần chắc chắn cho một đợt học bổng cụ thể, nên xem thông báo từng đợt hoặc hỏi Ban Công tác sinh viên — ngữ cảnh này chưa có quy định riêng cho trường hợp đó.

Trích dẫn:

- `kb_01_quy_che__qd5445-2025_12.md` · Điều 19 — QĐ 5445/QĐ-ĐHBK: Cảnh báo học tập và buộc thôi học
- `kb_18_he_thong_so__hd-cong-thong-tin-sv-2026_05.md` · Các mục kết quả học tập trên cổng (tổng kết học kỳ, trung bình tích lũy, tín chỉ, mức cảnh báo) — Cổng thông tin sinh viên ctt.hust.edu.vn (sổ tay CTSV) (tiếp)
- `kb_12_hoc_bong__thamkhao_01.md` · 1. Học bổng và hỗ trợ tài chính
- `kb_18_he_thong_so__hd-cong-thong-tin-sv-2026_04.md` · Các mục kết quả học tập trên cổng (tổng kết học kỳ, trung bình tích lũy, tín chỉ, mức cảnh báo) — Cổng thông tin sinh viên ctt.hust.edu.vn (sổ tay CTSV) (tiếp)
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_08.md` · Điều 9 — Quy định học bổng Trần Đại Nghĩa 2026: Hồ sơ đăng ký xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_05.md` · Điều 4 — Quy định học bổng khuyến khích học tập 2023: Nguyên tắc xét cấp học bổng
- `kb_13_ren_luyen__hd-ren-luyen-2026_09.md` · Điều 7 — Quy định đánh giá kết quả rèn luyện 2026: Sử dụng kết quả đánh giá
- `kb_30_hoc_phan_soict__thamkhao_10.md` · 3. IT3090 — Cơ sở dữ liệu
- `kb_13_ren_luyen__qd10370-2026_05.md` · Điều 24 — Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK): Sử dụng kết quả rèn luyện

## local · câu 5. Trường có những loại học bổng nào?

> Theo các văn bản trong ngữ cảnh, Trường có 2 loại học bổng được quy định chi tiết:
>
> **1. Học bổng khuyến khích học tập (KKHT)** — Quy định ngày 18/7/2023, áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học (Điều 1, 2):
> - Cấp theo từng học kỳ chính, dựa trên thành tích học tập và rèn luyện của học kỳ chính liền trước (Điều 2 khoản 1).
> - Có 3 mức (Điều 2 khoản 4): loại khá (C) = tổng học phí các học phần tính GPA; loại giỏi (B) = 1,2 lần loại C; loại xuất sắc (A) = 1,5 lần loại C.
> - Quỹ bằng 8% học phí của học kỳ lấy điểm xét (Điều 2 khoản 3).
>
> **2. Học bổng Trần Đại Nghĩa** — Quy định ngày 2/10/2026, hiệu lực từ HK1 năm học 2026-2027, áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, học viên cao học và nghiên cứu sinh chính quy (Điều 2):
> - Dành cho sinh viên có hoàn cảnh kinh tế gia đình đặc biệt khó khăn thuộc 3 nhóm đối tượng (Điều 5): sinh viên mới trúng tuyển học kỳ 1 năm thứ nhất đạt điều kiện về giải học sinh giỏi/điểm tuyển sinh; sinh viên từ học kỳ 2 trở đi đạt GPA ≥ 2,0 và điểm rèn luyện ≥ 50; sinh viên mồ côi cả cha và mẹ, không có nguồn nuôi dưỡng và không thuộc diện miễn giảm học phí.
> - Mức học bổng (Điều 8): 50% hoặc 100% học phí tùy đối tượng; riêng đối tượng tại Điều 6 có 2 mức 50 triệu và 25 triệu đồng/năm học.
>
> Ngoài ra, thông báo xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (dành cho K67–K71) chia mức theo 4 nhóm: Nhóm 1 và Nhóm 2 có 2 mức 50% và 100% học phí; Nhóm 3 bằng 100% học phí; Nhóm 4 có 2 mức 5 triệu và 10 triệu đồng. Lưu ý thông báo này đã hết hạn (mốc cuối 09/10/2026), chỉ dùng tham khảo.
>
> Thắc mắc về học bổng KKHT các mức A, B, C, chuyển/nhận tiền và tài khoản nhận học bổng thì liên hệ Ban Công tác sinh viên (phòng 103-104 C1) theo [Sổ tay CTSV – hướng dẫn thủ tục Ban Đào tạo](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).

Trích dẫn:

- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_03.md` · Điều 2 — Quy định học bổng khuyến khích học tập 2023: Các quy định chung
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_07.md` · Điều 8 — Quy định học bổng Trần Đại Nghĩa 2026: Mức Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_04.md` · Điều 3 — Quy định học bổng Trần Đại Nghĩa 2026: Nguồn kinh phí
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__tb-hoc-bong-tdn-20261-bv51636-2026_03.md` · Mức học bổng Trần Đại Nghĩa theo nhóm và hồ sơ đăng ký học kỳ 2026.1 — Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636)
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_03.md` · Điều 2 — Quy định học bổng Trần Đại Nghĩa 2026: Đối tượng áp dụng
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_05.md` · Hạng mục thủ tục Học bổng khuyến khích học tập các mức A, B, C Chuyển/nhận tiền học; …: nơi nộp, email người tiếp nhận, mẫu đơn (TT 05.–06.: [Hồ sơ cá nhân]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_05.md` · Điều 4 — Quy định học bổng khuyến khích học tập 2023: Nguyên tắc xét cấp học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_05.md` · Điều 5 — Quy định học bổng Trần Đại Nghĩa 2026: Tiêu chuẩn đối với sinh viên
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_06.md` · Điều 6 — Quy định học bổng khuyến khích học tập 2023: Hội đồng xét, cấp học bổng

## global · câu 1. Tổng quan các quy định về học bổng

> Có 4 nhóm quy định học bổng đang hiện hành trong ngữ cảnh, mỗi nhóm áp cho đối tượng khác nhau:
>
> **1. Học bổng Trần Đại Nghĩa (QĐ 02/10/2026, hiệu lực từ HK1 2026-2027)** — áp dụng đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học:
> - Nguyên tắc: xét theo học kỳ với trường hợp tại Điều 5; xét theo học kỳ và cấp theo năm học với trường hợp tại Điều 6 (Điều 7 khoản 1). Không xét nếu không đăng ký học tập tại thời điểm xét, đang bị kỷ luật từ cảnh cáo trở lên, hoặc đã nhận học bổng khác bằng tiền mặt trên 10 triệu đồng/học kỳ (sinh viên) hay trên 20 triệu đồng/năm học (học viên cao học, nghiên cứu sinh) (Điều 7 khoản 2–4).
> - Mức: 50% hoặc 100% học phí các học phần phải đóng trong kỳ xét (Điều 8 khoản 1–3); với đối tượng tại Điều 6 là 50 triệu hoặc 25 triệu đồng/năm học (Điều 8 khoản 4).
> - Kèm theo quy định này còn có hỗ trợ khó khăn rủi ro đột xuất (bệnh hiểm nghèo, tai nạn nặng, gia đình gặp thiên tai/dịch bệnh/hỏa hoạn; mức 5 triệu hoặc 10 triệu đồng/lần, không quá 01 lần/học kỳ — Điều 10) và hỗ trợ lãi suất vay vốn ngân hàng.
> - Đầu mối: Ban Công tác sinh viên tiếp nhận, thẩm định hồ sơ và trình Hội đồng; Ban Đào tạo cung cấp kết quả học tập; Ban Tài chính - Kế hoạch quản lý kinh phí (Điều 12).
>
> **2. Học bổng khuyến khích học tập (QĐ 18/07/2023, hiệu lực từ HK1 2023-2024)** — áp dụng sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa:
> - Cấp theo từng học kỳ chính, dựa trên thành tích học tập và rèn luyện của học kỳ chính liền trước (Điều 2 khoản 1).
> - Quỹ bằng 8% học phí của học kỳ lấy điểm xét; 3 mức: loại C bằng tổng học phí các học phần tính GPA, loại B bằng 1,2 lần loại C, loại A bằng 1,5 lần loại C (Điều 2 khoản 3–4).
>
> **3. Học bổng cho sinh viên khuyết tật (QĐ 6126/QĐ-ĐHBK ngày 28/07/2023)** — áp dụng đại học, hệ chính quy, không nêu riêng khóa; nguồn ghi trạng thái chưa xác nhận hiệu lực:
> - Sinh viên khuyết tật thuộc hộ nghèo, cận nghèo được hưởng học bổng 80% mức lương cơ sở/tháng, 12 tháng/năm học; kèm miễn học phí và hỗ trợ 1 triệu đồng/năm học mua phương tiện, đồ dùng học tập (mục 2.1).
>
> **4. Học bổng chương trình tài năng K71 (Thông báo 15/08/2026)** — chỉ áp dụng cho K71, 7 CTĐT tài năng tích hợp Cử nhân – Thạc sĩ:
> - Theo Nghị định 179/2026/NĐ-CP: cử nhân 5.500.000 đồng/tháng, thạc sĩ 7.400.000 đồng/tháng; học chương trình tích hợp hưởng 12 tháng/năm, tối đa 3 năm theo chế độ sinh viên và 2 năm theo chế độ học viên cao học (mục 3).
>
> **Lưu ý về đợt xét:** Thông báo xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (áp dụng K67–K71) đã hết hạn — hạn nộp hồ sơ giấy tại phòng 102 nhà C1 là 16h30 thứ Sáu 09/10/2026, kết quả công bố tuần 10 học kỳ 2026.1. Ngữ cảnh chưa có thông tin về đợt xét tiếp theo.
>
> Bạn muốn mình đặt nhắc cho một mốc học bổng sắp tới, hay tra kỹ điều kiện của nhóm nào?

Trích dẫn:

- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_10.md` · Điều 12 — Quy định học bổng Trần Đại Nghĩa 2026: Trách nhiệm của các đơn vị liên quan
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_02.md` · Điều 1 — Quy định học bổng khuyến khích học tập 2023: Phạm vi điều chỉnh và đối tượng áp dụng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_04.md` · Điều 4 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc hoạt động
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_07.md` · Điều 8 — Quy định học bổng Trần Đại Nghĩa 2026: Mức Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_01.md` · Quyết định ban hành, Điều 1 — Quy định học bổng khuyến khích học tập 2023: Ban hành Quy định xét cấp học bổng KKHT
- `kb_11_hoc_phi__hd-hoc-bong-tdn-2026_01.md` · Điều 10 — Quy định học bổng Trần Đại Nghĩa 2026: Hỗ trợ khó khăn rủi ro đột xuất
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_07.md` · Điều 7 — Quy định học bổng khuyến khích học tập 2023: Điều khoản thi hành
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_03.md` · Điều 2 — Quy định học bổng khuyến khích học tập 2023: Các quy định chung
- `kb_01_quy_che__qd6126-2023_04.md` · Mục 2.1 — Hỗ trợ sinh viên khuyết tật (QĐ 6126/2023): Hỗ trợ về tài chính
- `kb_08_tai_nang_k71__tb-xet-tuyen-tai-nang-k71-2026_03.md` · Mục 3 — Thông báo xét tuyển chương trình tài năng K71 (15/08/2026): Chính sách học bổng
- `kb_12_hoc_bong__tb-hoc-bong-tdn-20261-bv51636-2026_05.md` · Đăng ký trên eHUST/qldt, nộp hồ sơ giấy và thời gian công bố kết quả học kỳ 2026.1 — Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636)

## global · câu 2. Điều kiện bảo lưu là gì?

> **Điều kiện bảo lưu (nghỉ học tạm thời): có lý do chính đáng — sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự… — và có minh chứng kèm theo.** Đây là nội dung từ tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc của Trường, và phạm vi ghi là "theo nội dung, không mặc định cho mọi khóa".
>
> Các điểm liên quan mà nguồn nêu:
>
> - **Hồ sơ và nơi nộp:** nộp đơn kèm minh chứng tại Ban Đào tạo, phòng 109 nhà C1 (theo hướng dẫn thủ tục Ban Đào tạo cập nhật 17/10/2026); đầu mối là chuyên viên Nguyễn Kim Huệ, email hue.nguyenkim@hust.edu.vn. Mẫu đơn tải trên [trang thủ tục Ban Đào tạo – sổ tay CTSV](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi), dòng TT 23 "Xin nghỉ học dài hạn (bảo lưu) – [Nghỉ học]".
> - **Điều kiện kèm theo (hướng dẫn 2026):** phải hoàn thành công nợ học phí trước khi nộp đơn. Sinh viên các chương trình với ĐH TROY cần liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) để được tư vấn và xác nhận trước khi nộp.
> - **Nếu nghỉ vì lý do sức khỏe:** đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và ảnh chụp giấy tờ minh chứng của cơ sở y tế nơi điều trị/khám bệnh; mang bệnh án và giấy tờ khám khi tới xin xác nhận, hoặc khám trực tiếp tại Trung tâm Y tế BK. Giấy tờ y tế là dữ liệu riêng tư — chỉ nộp qua kênh chính thức, đừng dán vào chat.
> - **Sau khi được duyệt:** xem số quyết định tại mục Hồ sơ SV trên cổng thông tin sinh viên ctt.hust.edu.vn. Muốn học lại phải làm thủ tục tiếp nhận trở lại đúng lịch của học kỳ mục tiêu (không dùng mốc của kỳ trước); bảng lịch trong nguồn chỉ là ví dụ các kỳ 2025.2–2026.1, đều đã qua so với hôm nay.
>
> Vì đây là tài liệu tổng hợp, bạn nên xác nhận lại điều kiện và mẫu đơn hiện hành với Ban Đào tạo (email trên) trước khi nộp. Cần thì mình soạn giúp email hỏi/đơn theo mẫu.

Trích dẫn:

- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Điều kiện
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Lịch tiếp nhận trở lại học (ví dụ)
- `kb_05_bao_luu_thoi_hoc__thamkhao_03.md` · 3. Nghỉ học dài hạn (bảo lưu) và tiếp nhận học trở lại
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_13.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_14.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV) (tiếp)
- `kb_05_bao_luu_thoi_hoc__thamkhao_04.md` · 7. Checklist trước khi nộp đơn bảo lưu hoặc xin trở lại học
- `kb_30_hoc_phan_soict__hd-ctdt-hoc-phan-soict-2026_366.md` · IT4931 Lưu trữ và xử lý dữ liệu lớn (Bigdata storage and processing) — mô tả học phần, CTĐT KHMT, KTMT, Tài năng KHMT (tiếp)
- `kb_29_ky_nang_hoc__thamkhao_04.md` · 7. Dùng email trường khi nộp đơn và theo dõi hồ sơ
- `kb_24_thuc_tap__thamkhao_03.md` · 7. Trong thời gian thực tập

## global · câu 3. So sánh bảo lưu và thôi học

> Bảo lưu là **tạm dừng học có thời hạn rồi quay lại được**, còn thôi học là **chấm dứt hẳn việc học tại trường** — và theo Quy chế đào tạo 2025, đã có quyết định cho thôi học thì **không được tiếp nhận trở lại**.
>
> **Bản chất và căn cứ**
> - Bảo lưu (nghỉ học tạm thời): thủ tục hành chính, cần lý do chính đáng (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và có minh chứng — theo tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc.
> - Thôi học: Điều 16 khoản 5 QĐ 5445/QĐ-ĐHBK (Quy chế đào tạo 2025, hiệu lực từ HK1 2025-2026, áp dụng đại học) quy định sinh viên thấy không đủ điều kiện hoặc không muốn tiếp tục học thì làm đơn đề nghị thôi học và được xem xét cho thôi học.
>
> **Hệ quả học phần và học phí**
> - Khi nghỉ tạm thời có hiệu lực, các học phần đã đăng ký trong học kỳ bị hủy và tính học phí theo khoản 4 Điều 9 Quy chế; trừ các trường hợp tại điểm b, điểm c khoản 2 Điều 16 sẽ do Giám đốc ĐHBK Hà Nội quyết định việc tính học phí (Điều 16 khoản 4 QĐ 5445).
> - Với thôi học, quy chế không nêu cơ chế quay lại; việc nhận hồ sơ/giấy tờ có thể phụ thuộc hoàn tất công nợ và thanh toán ra trường (tài liệu tổng hợp tham khảo).
>
> **Thủ tục bảo lưu** (theo Hướng dẫn thủ tục Ban Đào tạo ngày 17/10/2026, áp dụng đại học)
> - Nộp đơn theo mẫu [Nghỉ học] cho chuyên viên Nguyễn Kim Huệ (Ban Đào tạo, phòng 109 nhà C1), email hue.nguyenkim@hust.edu.vn; mẫu đơn tải trên [Sổ tay CTSV – thủ tục Ban Đào tạo](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi), mục 23.
> - Phải hoàn thành công nợ học phí trước khi nộp đơn.
> - Nghỉ vì lý do sức khỏe: đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu), kèm ảnh giấy tờ minh chứng của cơ sở y tế; mang bệnh án khi tới xin xác nhận.
> - Sinh viên các chương trình với ĐH TROY liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) trước khi nộp.
>
> **Quay lại học**
> - Sau bảo lưu phải làm thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu, không tự động được xếp lớp dù hết thời gian bảo lưu; mốc nộp đơn theo hướng dẫn từng đợt (tài liệu tổng hợp tham khảo).
>
> **Riêng lưu học sinh** (Điều 7 Quy định quản lý và hỗ trợ lưu học sinh 2025, áp dụng lưu học sinh đang học): tạm ngừng học tập — lưu học sinh Hiệp định phải có văn bản đồng ý của phía gửi đào tạo và được ĐHBK Hà Nội chấp thuận bằng văn bản; lưu học sinh ngoài Hiệp định theo quy chế đào tạo hoặc thỏa thuận, hợp đồng đào tạo.
>
> Lưu ý: khung xử lý kỷ luật sinh viên 2026 cũng có hình thức "buộc thôi học" — đó là thôi học do kỷ luật, khác với tự nguyện thôi học ở trên. Ngữ cảnh chưa có quy định về thời hạn bảo lưu tối đa, bạn cần hỏi Ban Đào tạo.

Trích dẫn:

- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Điều kiện
- `kb_05_bao_luu_thoi_hoc__thamkhao_03.md` · 3. Nghỉ học dài hạn (bảo lưu) và tiếp nhận học trở lại
- `kb_05_bao_luu_thoi_hoc__thamkhao_01.md` · 1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục
- `kb_05_bao_luu_thoi_hoc__qd5445-2025_02.md` · Điều 16 — QĐ 5445/QĐ-ĐHBK: Nghỉ học tạm thời và tự nguyện thôi học (tiếp — khoản 4–5)
- `kb_05_bao_luu_thoi_hoc__thamkhao_02.md` · Phân biệt ba trạng thái
- `kb_17_don_vi_lien_he__hd-thu-tuc-ban-dao-tao-2026_13.md` · Hạng mục thủ tục Xin nghỉ học dài hạn (bảo lưu): nơi nộp, email người tiếp nhận, mẫu đơn (TT 23.–23.: [Nghỉ học]) — Thủ tục, thắc mắc học tập và học phí gửi Ban Đào tạo (sổ tay CTSV)
- `kb_14_ky_luat__hd-khung-ky-luat-2026_04.md` · Nhóm I — Khung xử lý kỷ luật sinh viên 2026: Nhóm các vi phạm về liêm chính học thuật
- `kb_05_bao_luu_thoi_hoc__thamkhao_04.md` · 7. Checklist trước khi nộp đơn bảo lưu hoặc xin trở lại học
- `kb_26_trao_doi_quoc_te__hd-luu-hoc-sinh-2025_09.md` · Điều 7 — Quy định quản lý và hỗ trợ lưu học sinh 2025: Điều chỉnh thời gian học tập, tạm ngừng học tập, chuyển ngành học, chuyển cơ sở giáo dục
- `kb_14_ky_luat__hd-khung-ky-luat-2026_03.md` · Phạm vi và cách đọc khung — Khung xử lý kỷ luật sinh viên 2026: Quy định về một số nội dung vi phạm và khung xử lý kỷ luật
- `kb_14_ky_luat__hd-khung-ky-luat-2026_09.md` · Nhóm III — Khung xử lý kỷ luật sinh viên 2026: Nhóm các vi phạm về đạo đức, lối sống và văn hóa học đường (tiếp)
- `kb_14_ky_luat__hd-khung-ky-luat-2026_10.md` · Nhóm IV — Khung xử lý kỷ luật sinh viên 2026: Nhóm các hành vi vi phạm an ninh trật tự, pháp luật và tệ nạn xã hội

## global · câu 4. Mối quan hệ giữa cảnh báo học tập và học bổng

> Các tài liệu trong ngữ cảnh **không nêu mối quan hệ trực tiếp** giữa cảnh báo học tập và việc xét cấp học bổng — không có quy định nào dùng mức cảnh báo làm điều kiện hay trường hợp loại trừ khi xét học bổng. Dưới đây là những gì các nguồn thực sự nói, theo từng nhóm:
>
> **1. Cảnh báo học tập (QĐ 5445/QĐ-ĐHBK, Điều 19)**
> - Đánh giá cuối mỗi học kỳ chính, có 3 mức; không xét cảnh báo với học kỳ hè (khoản 1, mục e).
> - Bị cảnh báo từ mức 2 trở lên thì bị hạn chế khối lượng học tập ở học kỳ 1 của năm học: CTĐT chuẩn tối đa 14 TC, tối thiểu 8 TC; ELITECH và CTĐT hợp tác quốc tế tối đa 18 TC, tối thiểu 8 TC (khoản 2).
> - Bị cảnh báo mức 3 lần thứ hai liên tiếp thì buộc thôi học (khoản 3, mục a).
>
> **2. Điều kiện xét học bổng Trần Đại Nghĩa 2026 (Điều 7)**
> Các trường hợp không xét, cấp học bổng được nêu là: không đăng ký học tập tại thời điểm xét; đang bị kỷ luật từ mức cảnh cáo trở lên; đã nhận học bổng khác bằng tiền mặt vượt mức quy định; đã được miễn 100% học phí theo chế độ chính sách (với một số đối tượng). **Không có điều kiện nào về cảnh báo học tập.**
>
> **3. Kết quả rèn luyện (QĐ 10370/QĐ-ĐHBK, Điều 24)**
> Kết quả đánh giá rèn luyện được dùng trong xét duyệt học bổng, xét khen thưởng, xét tham gia giao lưu trao đổi quốc tế (khoản 2). Đây là kênh gián tiếp: rèn luyện yếu có thể ảnh hưởng xét học bổng, nhưng quy chế không nói cảnh báo học tập tự động kéo theo hạ loại rèn luyện.
>
> **4. Học bổng khuyến khích học tập và các học bổng khác**
> Theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc), học bổng khuyến khích học tập xét theo thành tích học tập và rèn luyện của học kỳ liền trước, nhưng dữ liệu không nêu điều kiện liên quan đến cảnh báo học tập. Mỗi học bổng có điều kiện riêng, không dùng điều kiện của học bổng này để kết luận cho học bổng khác.
>
> Tóm lại: cảnh báo học tập ảnh hưởng trực tiếp đến khối lượng tín chỉ được đăng ký và nguy cơ buộc thôi học, chứ không phải một tiêu chí loại trừ học bổng theo các văn bản ở trên. Muốn chắc với một học bổng cụ thể, bạn nên đọc đúng thông báo của đợt đó và hỏi Ban Công tác sinh viên — đơn vị thường trực Hội đồng xét học bổng Trần Đại Nghĩa (Điều 13).

Trích dẫn:

- `kb_01_quy_che__qd5445-2025_12.md` · Điều 19 — QĐ 5445/QĐ-ĐHBK: Cảnh báo học tập và buộc thôi học
- `kb_18_he_thong_so__hd-cong-thong-tin-sv-2026_05.md` · Các mục kết quả học tập trên cổng (tổng kết học kỳ, trung bình tích lũy, tín chỉ, mức cảnh báo) — Cổng thông tin sinh viên ctt.hust.edu.vn (sổ tay CTSV) (tiếp)
- `kb_12_hoc_bong__thamkhao_01.md` · 1. Học bổng và hỗ trợ tài chính
- `kb_18_he_thong_so__hd-cong-thong-tin-sv-2026_04.md` · Các mục kết quả học tập trên cổng (tổng kết học kỳ, trung bình tích lũy, tín chỉ, mức cảnh báo) — Cổng thông tin sinh viên ctt.hust.edu.vn (sổ tay CTSV) (tiếp)
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_08.md` · Điều 9 — Quy định học bổng Trần Đại Nghĩa 2026: Hồ sơ đăng ký xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_12.md` · Điều 13 — Quy định học bổng Trần Đại Nghĩa 2026: Hội đồng xét, cấp Học bổng Trần Đại Nghĩa, hỗ trợ lãi suất vay vốn ngân hàng
- `kb_13_ren_luyen__qd10370-2026_05.md` · Điều 24 — Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK): Sử dụng kết quả rèn luyện
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_11.md` · Điều 12 — Quy định học bổng Trần Đại Nghĩa 2026: Trách nhiệm của các đơn vị liên quan (tiếp — khoản 4–5)
- `kb_14_ky_luat__qd10370-2026_03.md` · Điều 10 — Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK): Công tác khen thưởng và kỷ luật sinh viên

## global · câu 5. Trường có những loại học bổng nào?

> Trường có 4 nhóm học bổng được nêu trong tài liệu mình tra được:
>
> **1. Học bổng khuyến khích học tập (KKHT)** — theo Quy định xét cấp học bổng KKHT ngày 18/7/2023, áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học (Điều 2):
> - Xét theo từng học kỳ chính, dựa trên thành tích học tập và rèn luyện của học kỳ chính liền trước.
> - Có 3 mức: loại khá (C) bằng tổng học phí các học phần tính GPA; loại giỏi (B) bằng 1,2 lần loại C; loại xuất sắc (A) bằng 1,5 lần loại C.
> - Quỹ học bổng bằng 8% học phí của học kỳ lấy điểm xét cấp.
>
> **2. Học bổng Trần Đại Nghĩa** — theo Quy định ngày 2/10/2026, hiệu lực từ HK1 năm học 2026-2027, áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học (Điều 2, Điều 8):
> - Có 2 mức 50% và 100% học phí các học phần phải đóng tại học kỳ xét cấp (với một số đối tượng); riêng đối tượng tại Điều 6 có mức 50 triệu và 25 triệu đồng/năm học.
> - Xét theo học kỳ (Điều 7); không xét nếu đang bị kỷ luật từ cảnh cáo trở lên, hoặc đã nhận học bổng khác bằng tiền mặt trên 10 triệu đồng trong học kỳ xét cấp (với sinh viên).
> - Đợt xét HK 2026.1 dành cho K67–K71 đã hết hạn (mốc cuối 09/10/2026); chưa có thông tin về đợt tiếp theo.
>
> **3. Học bổng hằng tháng cho sinh viên khuyết tật** — theo QĐ 6126/QĐ-ĐHBK ngày 28/7/2023, hệ chính quy: sinh viên khuyết tật thuộc hộ nghèo, cận nghèo được hưởng học bổng 80% mức lương cơ sở/tháng, 12 tháng/năm học (mục 2.1).
>
> **4. Học bổng của Nhà nước cho chương trình đào tạo tài năng** — theo Nghị định 179/2026/NĐ-CP, nêu trong Thông báo xét tuyển chương trình tài năng K71 ngày 15/8/2026 (chỉ áp dụng cho K71, 7 CTĐT tài năng): cử nhân 5.500.000 đồng/tháng, thạc sĩ 7.400.000 đồng/tháng; học chương trình tích hợp được hưởng 12 tháng/năm, tối đa 3 năm bậc đại học và 2 năm bậc cao học.
>
> Ngoài ra, Quy định học bổng Trần Đại Nghĩa còn có **hỗ trợ khó khăn rủi ro đột xuất** (Điều 10): 5 triệu hoặc 10 triệu đồng/lần, không quá 1 lần/học kỳ — đây là khoản hỗ trợ, không phải học bổng xét theo thành tích.

Trích dẫn:

- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_03.md` · Điều 2 — Quy định học bổng khuyến khích học tập 2023: Các quy định chung
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_07.md` · Điều 8 — Quy định học bổng Trần Đại Nghĩa 2026: Mức Học bổng
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_04.md` · Điều 3 — Quy định học bổng Trần Đại Nghĩa 2026: Nguồn kinh phí
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_06.md` · Điều 7 — Quy định học bổng Trần Đại Nghĩa 2026: Nguyên tắc xét, cấp Học bổng
- `kb_12_hoc_bong__tb-hoc-bong-tdn-20261-bv51636-2026_03.md` · Mức học bổng Trần Đại Nghĩa theo nhóm và hồ sơ đăng ký học kỳ 2026.1 — Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636)
- `kb_12_hoc_bong__hd-hoc-bong-tdn-2026_03.md` · Điều 2 — Quy định học bổng Trần Đại Nghĩa 2026: Đối tượng áp dụng
- `kb_12_hoc_bong__tb-hoc-bong-tdn-20261-bv51636-2026_02.md` · Đối tượng được đăng ký và trường hợp không xét học bổng Trần Đại Nghĩa học kỳ 2026.1 — Xét học bổng Trần Đại Nghĩa học kỳ 2026.1 (CTT bài viết 51636) (tiếp)
- `kb_01_quy_che__qd6126-2023_04.md` · Mục 2.1 — Hỗ trợ sinh viên khuyết tật (QĐ 6126/2023): Hỗ trợ về tài chính
- `kb_08_tai_nang_k71__tb-xet-tuyen-tai-nang-k71-2026_03.md` · Mục 3 — Thông báo xét tuyển chương trình tài năng K71 (15/08/2026): Chính sách học bổng
- `kb_11_hoc_phi__hd-hoc-bong-tdn-2026_01.md` · Điều 10 — Quy định học bổng Trần Đại Nghĩa 2026: Hỗ trợ khó khăn rủi ro đột xuất
- `kb_12_hoc_bong__hd-hoc-bong-kkht-2023_05.md` · Điều 4 — Quy định học bổng khuyến khích học tập 2023: Nguyên tắc xét cấp học bổng
- `kb_01_quy_che__qd6126-2023_08.md` · Mục 3.5 — Hỗ trợ sinh viên khuyết tật (QĐ 6126/2023): Phòng Cơ sở vật chất

# Chạy lại sau khi sửa (local câu 1 và 2)

Ghi chú gửi model dặn không nhắc tới bản tổng hợp; `links.repair_links` đưa link chép sai về link trong nguồn. Hai câu này không còn nhắc "bản tổng hợp", GraphRAG hay mốc 2 năm, mọi link đều có trong nguồn. Model lần này chép đúng link, nên phần sửa link được kiểm trên câu trả lời đã lưu ở trên (sửa đúng 1 link, 9 câu còn lại không đổi).

## local · câu 1. Tổng quan các quy định về học bổng (51.5 s, 12 trích dẫn)

> Có hai văn bản quy định học bổng đang hiện hành, mỗi văn bản có đối tượng và nguyên tắc riêng; đầu mối xử lý hồ sơ là Ban Công tác Sinh viên.
>
> **1. Học bổng khuyến khích học tập (KKHT) — Quy định ngày 18/7/2023, hiệu lực từ đợt xét HK1 2023-2024**
> - Áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất (Điều 1).
> - Xét theo kết quả học tập và rèn luyện của học kỳ liền trước để cấp cho học kỳ sau; xét theo khóa, ngành, ưu tiên từ loại A đến C, GPA cao đến thấp cho đến hết quỹ, GPA bằng nhau thì ưu tiên điểm rèn luyện cao hơn (Điều 4 khoản 1, 2).
> - Không xét cấp nếu: bị kỷ luật từ khiển trách trở lên tại thời điểm xét; đăng ký dưới 15 tín chỉ tại học kỳ lấy điểm xét (trừ HK1 năm thứ nhất); đăng ký dưới 6 tín chỉ tại học kỳ cấp học bổng; học quá thời gian kế hoạch chuẩn; học chương trình do trường đối tác nước ngoài cấp một văn bằng duy nhất (Điều 4 khoản 3).
>
> **2. Học bổng Trần Đại Nghĩa, hỗ trợ rủi ro đột xuất và hỗ trợ lãi suất vay vốn — văn bản ngày 2/10/2026, hiệu lực từ HK1 2026-2027**
> - Áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học (Điều 4, Điều 7).
> - Nguyên tắc: các khoản đóng góp là tự nguyện, không vì lợi nhuận; xét cấp công khai, minh bạch, tuân thủ quy định tài chính (Điều 4).
> - Xét theo học kỳ với các trường hợp tại Điều 5; xét theo học kỳ và cấp theo năm học với các trường hợp tại Điều 6 (Điều 7 khoản 1).
> - Không xét cấp nếu: không đăng ký học tập tại thời điểm xét; đang bị kỷ luật từ cảnh cáo trở lên; đã nhận học bổng khác bằng tiền mặt từ nguồn của Đại học, ngân sách Nhà nước hoặc tài trợ qua Đại học với giá trị trên 10 triệu đồng/học kỳ (sinh viên) hoặc trên 20 triệu đồng/năm học (học viên cao học, nghiên cứu sinh); đã được miễn 100% học phí theo chế độ chính sách nếu thuộc khoản 1, 2 Điều 5 (Điều 7 khoản 2–5).
> - Nếu quỹ không đủ, Hội đồng ưu tiên theo mức độ khó khăn, hoàn cảnh đặc biệt, sau đó xét kết quả học tập, rèn luyện (Điều 7 khoản 6).
> - Mức học bổng: 50% hoặc 100% học phí các học phần phải đóng tại học kỳ xét (khoản 1, 2 Điều 5); 100% học phí (khoản 3 Điều 5); 50 triệu hoặc 25 triệu đồng/năm học với đối tượng tại Điều 6 (Điều 8).
> - Hồ sơ nộp trực tuyến, gồm đơn theo mẫu Phụ lục I/II và minh chứng tùy từng đối tượng (Điều 9).
> - Hội đồng xét cấp do Giám đốc đại học thành lập, Chủ tịch là Phó Giám đốc phụ trách công tác sinh viên, Thường trực là Trưởng ban Công tác sinh viên (Điều 13).
> - Trách nhiệm: Ban Công tác sinh viên là đầu mối tiếp nhận, thẩm định hồ sơ, trình Hội đồng; Ban Đào tạo cung cấp kết quả và thời gian học tập; Ban Tài chính - Kế hoạch quản lý kinh phí (Điều 12).
>
> **3. Đầu mối và các loại học bổng khác**
> - Ban Công tác Sinh viên (phòng 101–104 nhà C1, email ctsv@hust.edu.vn) giải quyết hồ sơ, quy trình, điều kiện xét cấp và chi trả cho KKHT, Trần Đại Nghĩa, học bổng tài trợ, trao đổi, gắn kết quê hương… (Sổ tay CTSV – Liên hệ, giải đáp thắc mắc).
> - Ngoài ra còn học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học — theo tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc, nên xác nhận lại với Ban Công tác Sinh viên.
>
> Lưu ý: mỗi học bổng có điều kiện riêng, không lấy điều kiện của học bổng này để suy ra học bổng khác. Bạn muốn mình lập kế hoạch nhắc mốc nộp hồ sơ đợt tới không?

## local · câu 2. Điều kiện bảo lưu là gì? (26.2 s, 7 trích dẫn)

> Điều kiện để được bảo lưu (nghỉ học tạm thời) theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc của Trường): có **lý do chính đáng** — sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự… — và **có minh chứng** kèm theo.
>
> Vài điểm liên quan, theo hướng dẫn của Ban Đào tạo ngày 17/10/2026 (hiện hành, áp dụng cho bậc đại học):
> - **Công nợ học phí**: phải hoàn thành trước khi nộp đơn.
> - **Nếu nghỉ vì lý do sức khỏe**: đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và gửi kèm ảnh giấy tờ minh chứng của cơ sở y tế nơi điều trị/khám bệnh; mang bệnh án khi tới xin xác nhận, hoặc khám trực tiếp tại Trung tâm Y tế BK.
> - **Nơi nộp**: Ban Đào tạo, phòng 109 nhà C1; người tiếp nhận chuyên viên Nguyễn Kim Huệ (hue.nguyenkim@hust.edu.vn). Mẫu đơn tải ở mục 23 "Xin nghỉ học dài hạn (bảo lưu)" trên [Sổ tay CTSV – thủ tục Ban Đào tạo](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> - **Sinh viên chương trình với ĐH TROY**: liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) để được tư vấn và xác nhận trước khi nộp đơn.
> - Sau khi được chấp thuận, số quyết định xem trong mục Hồ sơ SV trên cổng ctt.hust.edu.vn. Khi quay lại học phải làm thủ tục tiếp nhận trở lại đúng lịch — không tự động được xếp lớp chỉ vì hết thời gian bảo lưu.
>
> Bạn nên xác nhận lại điều kiện và mẫu đơn với Ban Đào tạo vì đây là tài liệu tổng hợp, chưa đối chiếu văn bản gốc.

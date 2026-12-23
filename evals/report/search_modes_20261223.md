# Chạy thật bốn chế độ tìm kiếm (2026-12-23)

> Đo ở commit `589cb4b`, khi `local` và `global` còn trả thẳng chữ GraphRAG. Từ sau đó hai chế độ này có đoạn văn bản và trích dẫn.

5 câu, mỗi câu chạy cả bốn chế độ (ép chế độ), qua `StudentAdvisoryService.answer` như app. Riêng global câu 1 chạy bằng thư viện GraphRAG để đếm token. Index `output/` cũ hơn corpus. Không có giám khảo chấm; nhận xét là đọc tay một lượt, chưa đối chiếu từng con số với văn bản gốc.

## Thời gian (giây)

| Chế độ | Trung vị | Thấp nhất | Cao nhất | Trích dẫn |
|---|---|---|---|---|
| linear | 5.5 | 4.7 | 14.0 | 6–12 |
| hybrid | 26.3 | 25.7 | 37.1 | 6–12 |
| local | 20.8 | 16.1 | 21.5 | không |
| global | 36.6 | 25.6 | 53.7 | không |

Global level 0, đo một câu: 10 lượt gọi, 105,725 token vào, 13,557 token ra, 25.6 s, `rouyea98/deepseek-flash`. Ở level 2 (đo trước đó): 161 lượt, khoảng 1,85 triệu token vào.

## Router tự chọn gì

| # | Câu hỏi | `auto` |
|---|---|---|
| 1 | Tổng quan các quy định về học bổng | global |
| 2 | Điều kiện bảo lưu là gì? | linear |
| 3 | So sánh bảo lưu và thôi học | hybrid |
| 4 | Mối quan hệ giữa cảnh báo học tập và học bổng | local |
| 5 | Trường có những loại học bổng nào? | hybrid |

## Câu trả lời

### Câu 1. Tổng quan các quy định về học bổng

#### linear (14.0 s, 12 trích dẫn)

> Tùy loại học bổng bạn hỏi, quy định khác nhau. Mình tóm tắt từng trường hợp ngữ cảnh có:
> 
> **(1) Học bổng khuyến khích học tập** — áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học (Quy định xét cấp học bổng KKHT 2023):
> - Xét theo từng học kỳ chính, dựa trên thành tích học tập và rèn luyện của học kỳ chính liền trước; quỹ bằng 8% học phí của học kỳ lấy điểm xét (Điều 2).
> - 3 mức: loại C bằng tổng học phí các học phần tính GPA; loại B bằng 1,2 lần loại C; loại A bằng 1,5 lần loại C (Điều 2).
> - Tiêu chuẩn: loại C cần GPA ≥ 2,5 và điểm rèn luyện ≥ 65; loại B cần GPA ≥ 3,2 và rèn luyện ≥ 80; loại A cần GPA ≥ 3,6 và rèn luyện ≥ 90 (Điều 3).
> 
> **(2) Học bổng Trần Đại Nghĩa** — áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học (Quy định học bổng Trần Đại Nghĩa 2026, hiệu lực từ HK1 2026-2027):
> - Xét theo học kỳ với các trường hợp tại Điều 5, xét theo học kỳ và cấp theo năm học với trường hợp tại Điều 6; không xét nếu không đăng ký học tập tại thời điểm xét, đang bị kỷ luật từ cảnh cáo trở lên, hoặc đã nhận học bổng khác bằng tiền mặt từ nguồn của Đại học/ngân sách/nhà tài trợ quá 10 triệu đồng/học kỳ (sinh viên) hay quá 20 triệu đồng/năm học (học viên cao học, nghiên cứu sinh) (Điều 7).
> - Mức: đối tượng khoản 1 và khoản 2 Điều 5 hưởng 50% hoặc 100% học phí các học phần phải đóng tại học kỳ xét cấp (khoản 2 tính theo học kỳ lấy điểm); đối tượng khoản 3 Điều 5 hưởng 100% học phí; đối tượng Điều 6 hưởng 50 triệu hoặc 25 triệu đồng/năm học (Điều 8).
> - Hồ sơ nộp trực tuyến, gồm đơn theo mẫu Phụ lục I/II kèm giấy tờ minh chứng tùy đối tượng (Điều 9); đầu mối tiếp nhận là Ban Công tác sinh viên (Điều 12).
> 
> Riêng đợt xét học kỳ 2026.1 (chỉ K67–K71, theo thông báo trên e.hust.edu.vn): mức chia theo 4 nhóm — Nhóm 1 và Nhóm 2 hưởng 50% hoặc 100% học phí, Nhóm 3 hưởng 100% học phí, Nhóm 4 hưởng 5 triệu hoặc 10 triệu đồng. Đợt này **đã hết hạn** (mốc cuối 09/10/2026), ngữ cảnh chưa có thông báo đợt tiếp theo.
> 
> **(3) Học bổng tài trợ và các học bổng khác** — theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc): có học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học (Chương trình trọng điểm quốc gia). Bạn nên xác nhận lại với Ban Công tác sinh viên.
> 
> Bạn đang quan tâm trường hợp nào — KKHT, Trần Đại Nghĩa hay học bổng tài trợ?

#### hybrid (26.3 s, 12 trích dẫn)

> Tùy loại học bổng bạn hỏi, quy định khác nhau; dưới đây là từng trường hợp mà mình có căn cứ:
> 
> **(1) Học bổng khuyến khích học tập (xét theo kết quả mỗi học kỳ)** — áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, mọi khóa đang học:
> - Cấp theo từng học kỳ chính, dựa trên thành tích học tập và rèn luyện của học kỳ chính liền trước; quỹ bằng 8% học phí của học kỳ lấy điểm xét; 3 mức A/B/C (C bằng tổng học phí các học phần tính GPA, B = 1,2 lần C, A = 1,5 lần C) — Điều 2 Quy định xét cấp học bổng KKHT 2023.
> - Tiêu chuẩn: loại C GPA ≥ 2,5 và điểm rèn luyện ≥ 65; loại B GPA ≥ 3,2 và rèn luyện ≥ 80; loại A GPA ≥ 3,6 và rèn luyện ≥ 90 — Điều 3 cùng văn bản.
> 
> **(2) Học bổng Trần Đại Nghĩa** — theo Quy định học bổng Trần Đại Nghĩa 2026 (hiệu lực từ HK1 năm học 2026-2027), áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học:
> - Xét, cấp theo học kỳ (hoặc theo học kỳ và cấp theo năm học với một số đối tượng); không xét nếu không đăng ký học tập tại thời điểm xét, đang bị kỷ luật từ cảnh cáo trở lên, hoặc đã nhận học bổng khác bằng tiền mặt từ nguồn của Đại học/ngân sách/nhà tài trợ quá 10 triệu đồng trong học kỳ (với sinh viên) — Điều 7.
> - Mức: 50% hoặc 100% học phí các học phần phải đóng tại học kỳ xét (tùy nhóm đối tượng); riêng đối tượng theo Điều 6 là 50 triệu hoặc 25 triệu đồng/năm học — Điều 8.
> - Hồ sơ nộp trực tuyến, gồm đơn theo mẫu Phụ lục I/II và giấy tờ minh chứng tùy đối tượng — Điều 9.
> - Lưu ý: thông báo đợt xét học kỳ 2026.1 (dành cho K67–K71, hạn nộp 09/10/2026) **đã hết hạn**; chưa có thông tin về đợt tiếp theo.
> 
> **(3) Học bổng tài trợ và các học bổng khác** — chưa có thông tin chi tiết về điều kiện, mức và quy trình. Theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc), có các nhóm: học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học; đầu mối là Ban Công tác Sinh viên (Phòng 101–104 nhà C1, ctsv@hust.edu.vn) — nên xác nhận lại với Ban CTSV.
> 
> Bạn đang quan tâm trường hợp nào để mình đi sâu vào điều kiện và hồ sơ cụ thể?

#### local (19.8 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> ## Tổng quan quy định về học bổng
> 
> - **Nguyên tắc chung:** Mỗi học bổng có điều kiện riêng về đối tượng, kết quả học tập, kết quả rèn luyện, hoàn cảnh, hồ sơ và thời hạn; không dùng điều kiện của học bổng này để kết luận cho học bổng khác.
> 
> - **Đầu mối và thủ tục:** Ban Công tác Sinh viên giải quyết hồ sơ, quy trình xét cấp, điều kiện xét cấp và chi trả cho các học bổng: khuyến khích học tập, Trần Đại Nghĩa, tài trợ, trao đổi, gắn kết quê hương,... Quy trình này áp dụng cho các loại học bổng nêu trên.
> 
> - **Nhóm thủ tục cần tra cứu:** Hồ sơ học bổng, miễn/giảm học phí và vay vốn ngân hàng được duy trì trong Sổ tay CTSV; cần tra cứu theo nội dung đúng năm học/đợt áp dụng.
> 
> - **Học bổng khuyến khích học tập (KKHT):** Xét theo từng học kỳ chính, căn cứ thành tích học tập và rèn luyện của học kỳ chính liền trước; quỹ bằng **8% học phí** của học kỳ lấy điểm xét; có 3 mức A, B, C; xét theo khóa, ngành đào tạo và thứ tự ưu tiên từ loại A đến C, GPA cao đến thấp đến khi hết quỹ; công bố chậm nhất vào **tuần học thứ 10** của học kỳ cấp học bổng trên **ctt.hust.edu.vn**; cấp bằng chuyển khoản.
> 
> - **Điều kiện loại trừ KKHT:** Không xét cấp nếu bị kỷ luật từ khiển trách trở lên tại thời điểm xét; đăng ký dưới **15 tín chỉ** ở học kỳ lấy điểm xét (trừ HK1 năm học thứ nhất); đăng ký dưới **6 tín chỉ** ở học kỳ cấp học bổng; học quá thời gian kế hoạch học tập chuẩn; hoặc học chương trình do trường đối tác nước ngoài cấp một văn bằng tốt nghiệp duy nhất.
> 
> - **Phạm vi áp dụng KKHT:** Áp dụng cho đại học chính quy văn bằng thứ nhất, hiệu lực từ đợt xét, cấp HK1 năm học 2023-2024; trong bậc cử nhân không dùng điểm học phần bậc kỹ sư chuyên sâu đặc thù; không áp dụng với người học là học viên theo CTĐT KS.
> 
> - **Các học bổng/hỗ trợ khác:** Học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa **30 triệu đồng**), học bổng ngành Toán học; đồng thời có quy định riêng về học bổng Trần Đại Nghĩa, hỗ trợ rủi ro đột xuất và hỗ trợ lãi suất vay vốn.
> 
> - **Đơn vị liên quan:** Phòng Tài chính - Kế toán và Phòng Hành chính Tổng hợp có trưởng phòng chịu trách nhiệm thi hành quyết định về KKHT 2023; Phòng Tài chính - Kế toán phối hợp với Ban Công tác Sinh viên lập dự toán hàng năm cho sinh viên khuyết tật theo QĐ 6126/2023.

#### global (25.6 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> # Tổng quan các quy định về học bổng
> 
> **1. Học bổng khuyến khích học tập (KKHT)**
> - Áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học; văn bản hiện hành, hiệu lực từ đợt xét cấp HK1 năm học 2023-2024; các quy định trước đây trái với Quy định này đều hết hiệu lực thi hành (Điều 7).
> - Cấp theo từng học kỳ chính, căn cứ thành tích học tập và rèn luyện của học kỳ chính liền trước, xét theo khóa và ngành đào tạo đến khi hết quỹ; có 3 mức A, B, C; quỹ bằng 8% học phí của học kỳ lấy điểm xét cấp; thứ tự ưu tiên loại A đến C theo GPA; cấp qua chuyển khoản; điểm chuẩn từng mức công bố theo khóa, ngành đào tạo tương ứng.
> - Học bổng KKHT không áp dụng với người học (là học viên) theo CTĐT kỹ sư chuyên sâu đặc thù 180 tín chỉ, và việc xét học bổng bậc cử nhân không sử dụng điểm các học phần bậc kỹ sư chuyên sâu đặc thù (theo hướng dẫn học CTĐT này, chưa xác nhận hiệu lực).
> 
> **2. Học bổng Trần Đại Nghĩa, hỗ trợ khó khăn rủi ro đột xuất và hỗ trợ lãi suất vay vốn**
> - Quy định ban hành ngày 02/10/2026, là văn bản hiện hành, hiệu lực từ HK1 năm học 2026-2027 theo Điều 15; áp dụng cho người học đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học, chương trình cụ thể xác định theo Điều 2. Lưu ý: nội dung Điều 2 ghi Quyết định có hiệu lực kể từ ngày ký, trong khi mục 1934 chỉ ghi mốc HK1 năm học 2026-2027; dữ liệu chưa đủ căn cứ để chọn một mốc thay thế mốc kia. Quyết định 10662/QĐ-ĐHBK ngày 30/8/2026 là văn bản cũ, đã bị Quy định này thay thế.
> - *Hỗ trợ khó khăn rủi ro đột xuất* (Chương III): xét cấp thường xuyên, kịp thời cho người học có hoàn cảnh kinh tế gia đình khó khăn thuộc một trong ba nhóm tại Điều 10 khoản 1: (a) mắc bệnh hiểm nghèo, bệnh nan y phải điều trị thường xuyên; (b) gặp tai nạn ở mức độ nặng và phải điều trị dài ngày trong bệnh viện; (c) gia đình gặp thiên tai, dịch bệnh hoặc hỏa hoạn. Hồ sơ gồm đơn đề nghị xét cấp theo mẫu Phụ lục III HOẶC văn bản của cơ quan, tổ chức, cá nhân trong và ngoài Đại học đề nghị xét cấp, kèm hồ sơ minh chứng.
> - *Hỗ trợ lãi suất vay vốn Ngân hàng Chính sách xã hội* (Điều 11): người học có hoàn cảnh khó khăn đáp ứng điều kiện tại khoản 2 Điều 5, khoản 2 và khoản 3 Điều 6, và đã vay vốn theo Quyết định 157/2007/QĐ-TTg ngày 27/9/2007 (và/hoặc các quyết định sửa đổi, bổ sung, thay thế) HOẶC Quyết định 29/2025/QĐ-TTg ngày 28/8/2025; được xét cấp trong thời gian học tập theo thiết kế chương trình đào tạo chuẩn. Sinh viên được xét, cấp 2 đợt trong năm vào tháng 2 và tháng 8; học viên cao học và nghiên cứu sinh được xét vào tháng 2 hằng năm; mức vay tối đa được hỗ trợ là 75 triệu đồng/kỳ với sinh viên và 200 triệu đồng/năm với học viên cao học, nghiên cứu sinh. Đại học phối hợp với Ngân hàng Chính sách xã hội làm thủ tục chi trả trực tiếp tiền lãi suất định kỳ của sinh viên cho ngân hàng và thông báo kết quả cho sinh viên (Điều 11 khoản 6).
> - Đơn theo mẫu: người học vay theo Quyết định 157/2007/QĐ-TTg nộp đơn theo mẫu Phụ lục IV; vay theo Quyết định 29/2025/QĐ-TTg nộp đơn theo mẫu Phụ lục V. Quy định kèm 6 phụ lục: I, II là mẫu đơn đăng ký xét, cấp học bổng Trần Đại Nghĩa (hai mẫu khác nhau); III là đơn xét, cấp hỗ trợ khó khăn rủi ro đột xuất; IV, V là đơn hỗ trợ lãi suất vay vốn; VI là mẫu báo cáo kết quả học tập và nghiên cứu của nghiên cứu sinh.
> - Hồ sơ xét học bổng quy định tại Điều 9; việc thu thập, sử dụng, lưu trữ và bảo vệ thông tin, dữ liệu trong hồ sơ thực hiện theo Quy chế Công tác sinh viên, quy định của Đại học và pháp luật về bảo vệ dữ liệu cá nhân.
> - Dữ liệu ghi riêng: nếu sinh viên đã nhận học bổng KKHT có giá trị trên 10 triệu đồng trong HK2026.1 thì không được xét học bổng Trần Đại Nghĩa HK2026.1. Văn bản xét, cấp học bổng Trần Đại Nghĩa học kỳ I năm học 2026-2027 thuộc phạm vi K67–K71 được ghi trạng thái chưa xác nhận hiệu lực.
> - Điều 7 phân biệt cách xét: theo học kỳ đối với các trường hợp tại Điều 5; theo học kỳ và cấp theo năm học đối với các trường hợp tại Điều 6; dữ liệu không mô tả chi tiết nội dung Điều 5 và Điều 6.
> 
> **3. Hội đồng xét, cấp học bổng**
> - Hội đồng do Giám đốc HUST quyết định thành lập; Chủ tịch là thành viên Ban Giám đốc; Ủy viên thường trực là Trưởng Phòng/Ban chức năng Công tác sinh viên; thành phần gồm đại diện BAN CÔNG TÁC SINH VIÊN, BAN ĐÀO TẠO, Phòng Tài chính-Kế toán, Đoàn Thanh niên Cộng sản Hồ Chí Minh và Hội Sinh viên ĐHBK Hà Nội. Với học bổng và hỗ trợ lãi suất vay vốn: Chủ tịch Hội đồng là Phó Giám đốc đại học phụ trách công tác sinh viên, Thường trực là Trưởng ban Công tác sinh viên; Hội đồng làm việc tập thể, biểu quyết theo đa số, số phiếu ngang nhau thì quyết định theo ý kiến Chủ tịch; kết quả xét được trình Giám đốc đại học quyết định. Ban Công tác sinh viên tổng hợp hồ sơ trình Hội đồng và trình kết quả; Ban Tài chính - Kế hoạch là thành viên Hội đồng, trực tiếp quản lý kinh phí và định kỳ báo cáo Hội đồng.
> 
> **4. Học bổng, hỗ trợ cho sinh viên khuyết tật (QĐ 6126/QĐ-ĐHBK ngày 2023-07-28)**
> - Học bổng hằng tháng mức 80% mức lương cơ sở/tháng, hưởng 12 tháng/năm học, chỉ áp dụng cho sinh viên khuyết tật thuộc hộ nghèo hoặc cận nghèo.
> - Hỗ trợ kinh phí mua phương tiện, đồ dùng học tập 1 triệu đồng/năm học cho sinh viên khuyết tật thuộc hộ nghèo hoặc cận nghèo; trang bị cơ sở vật chất chuyên dụng tại khu nhà có sinh viên khuyết tật học tập. Sinh viên khuyết tật được miễn học phí theo quy định hiện hành của Nhà nước và của ĐHBK Hà Nội, không nêu điều kiện hộ nghèo/cận nghèo cho khoản này.
> - Mốc hiệu lực từ 2023-07-28 theo Điều 3, nhưng dữ liệu ghi trạng thái “chưa xác nhận hiệu lực”; phạm vi nêu ở mức đại học, không nêu riêng khóa, chương trình hoặc hệ chính quy.
> 
> **5. Miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập (Quy định ngày 06/10/2025)**
> - Hiệu lực từ ngày ký, áp dụng từ năm học 2025-2026; phạm vi: sinh viên đại học hệ chính quy văn bằng thứ nhất, tất cả các khóa đang học (Điều 2 khoản 2).
> - Hỗ trợ học tập (Điều 6 khoản 1) dành cho sinh viên người dân tộc thiểu số rất ít người, gồm 16 dân tộc: Cống, Mảng, Pu Péo, Si La, Cờ Lao, Bố Y, La Ha, Ngái, Chứt, Ơ Đu, Brâu, Rơ Măm, Lô Lô, Lự, Pà Thẻn, La Hủ; mức bằng 100% mức lương cơ sở/người/tháng, hưởng 6 tháng/học kỳ.
> - Hồ sơ theo Điều 10: đối tượng tại khoản 6 Điều 3 gồm đơn miễn, giảm học phí (Phụ lục I), đơn hỗ trợ học tập (Phụ lục III), bản kê khai thông tin cư trú (Phụ lục IV); đối tượng tại khoản 1 Điều 4 và khoản 2 Điều 4 có hồ sơ riêng theo khoản 7, khoản 8.
> 
> **6. Nội dung liên quan khác**
> - Quy chế công tác sinh viên HUST 2026 (QĐ 10370/QĐ-ĐHBK ngày 2026-08-23) áp dụng cho trình độ đại học, hình thức chính quy, văn bằng thứ nhất, tất cả các khóa đang học; có chế độ chính sách ưu đãi tại Điều 12 và hỗ trợ tài chính tại Điều 20 (hỗ trợ sinh viên ngành STEM và sinh viên khó khăn vay vốn ngân hàng chính sách xã hội, khai thác nguồn tài trợ, hỗ trợ kinh phí nghiên cứu sáng tạo, khởi nghiệp, trao đổi sinh viên quốc tế và học nâng cao ngoại ngữ).
> - Thông báo xét tuyển ngày 15/08/2026 vào CTĐT tài năng tích hợp Cử nhân – Thạc sĩ khóa K71 nêu chính sách học bổng của Nhà nước theo Nghị định số 179/2026/NĐ-CP.
> - Dữ liệu không có nội dung tổng quan riêng về các quy định học bổng ngoài các văn bản nêu trên.

### Câu 2. Điều kiện bảo lưu là gì?

#### linear (5.5 s, 6 trích dẫn)

> **Điều kiện bảo lưu (nghỉ học tạm thời): có lý do chính đáng kèm minh chứng** — như sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự. Đây là nội dung từ tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc của Trường, nên bạn nên xác nhận lại với Ban Đào tạo.
> 
> Vài điểm liên quan theo hướng dẫn của Ban Đào tạo (bản cập nhật 17/10/2026, hiện hành):
> 
> - **Nơi nộp:** phòng 109 nhà C1; người tiếp nhận: chuyên viên Nguyễn Kim Huệ, email hue.nguyenkim@hust.edu.vn.
> - **Điều kiện tiên quyết:** phải hoàn thành công nợ học phí trước khi nộp đơn.
> - **Nếu nghỉ vì lý do sức khỏe:** đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và gửi kèm ảnh giấy tờ minh chứng của cơ sở y tế nơi điều trị/khám bệnh; mang bệnh án khi tới xin xác nhận, hoặc khám trực tiếp tại Trung tâm Y tế BK.
> - **Sinh viên chương trình với ĐH TROY:** liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) để được tư vấn và xác nhận trước khi nộp đơn.
> - **Mẫu đơn:** tải ở mục 23 "Xin nghỉ học dài hạn (bảo lưu)" trên trang [Sổ tay CTSV – Ban Đào tạo hướng dẫn thủ tục, biểu mẫu](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> - Sau khi được duyệt, xem số quyết định tại mục Hồ sơ SV trên cổng ctt.hust.edu.vn.
> 
> Lưu ý thêm: khi quay lại học phải làm thủ tục tiếp nhận trở lại đúng lịch của học kỳ mục tiêu (không dùng mốc của kỳ trước). Nếu bạn cần, mình có thể soạn sẵn đơn nghỉ học dài hạn để bạn xem trước.

#### hybrid (25.7 s, 6 trích dẫn)

> Điều kiện bảo lưu (nghỉ học tạm thời) theo tài liệu tổng hợp tham khảo — chưa đối chiếu văn bản gốc của Trường — là: **có lý do chính đáng** (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) **và có minh chứng kèm theo**.
> 
> Vài điểm liên quan:
> - **Hồ sơ**: nộp đơn + minh chứng tại Ban Đào tạo, phòng 109 nhà C1 (tầng 1); người tiếp nhận: chuyên viên Nguyễn Kim Huệ, email hue.nguyenkim@hust.edu.vn. Mẫu đơn tải ở mục 23 "Xin nghỉ học dài hạn (bảo lưu)" trên [Sổ tay CTSV – Ban Đào tạo hướng dẫn thủ tục, biểu mẫu](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> - **Học phí**: cần hoàn thành công nợ học phí trước khi nộp đơn (hướng dẫn 2026).
> - **Nếu nghỉ vì lý do sức khỏe**: đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và giấy tờ minh chứng của cơ sở y tế; mang bệnh án khi tới xin xác nhận. Những giấy tờ này bạn nộp trực tiếp, đừng tải lên chat.
> - **Sinh viên chương trình với ĐH TROY**: liên hệ cô Nguyễn Kiều Anh (Ban Đào tạo, tầng 1 nhà C1) để xác nhận trước khi nộp đơn.
> - **Khi quay lại học**: phải làm thủ tục tiếp nhận trở lại đúng lịch của học kỳ mục tiêu; số quyết định cho phép nghỉ xem trong mục Hồ sơ SV trên ctt.hust.edu.vn.
> 
> Về **thời gian bảo lưu tối đa**, ngữ cảnh mình có chỉ nêu chung chung ("thường không quá 2 năm liên tục") trong bản tổng hợp tự động, chưa có văn bản chính thức xác nhận — bạn nên hỏi thẳng Ban Đào tạo (cô Huệ) cho đúng khóa của bạn.

#### local (16.1 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> ## Điều kiện bảo lưu (nghỉ học tạm thời)
> 
> - **Lý do chính đáng**: sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…
> - **Phải có minh chứng** kèm theo
> - **Thời gian tối đa**: theo quy chế hiện hành, thường không quá 2 năm liên tục, tổng thời gian học không vượt quá quy định
> - **Thủ tục**: nộp đơn + minh chứng tại Ban Đào tạo; khi trở lại học phải làm thủ tục tiếp nhận đúng lịch. Ghi chú biên tập cho biết nơi nộp dùng theo bài mới nhất là phòng 109 nhà C1
> 
> **Lưu ý**: Nếu nghỉ vì lý do sức khỏe, có yêu cầu xác nhận/tài liệu y tế theo hướng dẫn; hướng dẫn 2026 nêu cần hoàn thành công nợ học phí trước khi nộp đơn. Sau bảo lưu, sinh viên vẫn cần làm thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu, không tự động được xếp lớp.
> 
> *Phạm vi: nội dung mang tính tham khảo, không mặc định cho mọi khóa.*

#### global (35.5 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> Không có trong dữ liệu điều kiện cụ thể của việc bảo lưu.
> 
> - Trong phạm vi SOICT, điểm TTDN do doanh nghiệp chấm và GVHD xem xét; nguồn chỉ nêu "có thể bảo lưu điểm trong một số trường hợp theo hướng dẫn của đơn vị", không nêu điều kiện cụ thể của việc bảo lưu.
> - Về hồ sơ, dữ liệu chỉ nêu mẫu đơn bảo lưu là mẫu đơn do Ban Đào tạo ban hành; khi làm hồ sơ bảo lưu cần dùng đúng mẫu và kiểm tra yêu cầu chữ ký/xác nhận (theo ghi chú tham khảo).
> - Checklist trước khi nộp đơn bảo lưu hoặc xin trở lại học bắt đầu bằng việc xác định đúng loại thủ tục (nguồn nêu "nghỉ dài hạn") và mẫu đơn tương ứng; trước khi nộp, sinh viên phải kiểm tra công nợ, học phần đang đăng ký, thời gian hiệu lực của quyết định và yêu cầu xác nhận của khoa/viện; đơn phải gửi từ email trường cấp, đặt tiêu đề theo mẫu [Hạng mục] MSSV – Họ và tên, đính kèm tệp theo yêu cầu và lưu lại email/biên nhận; sau khi gửi phải kiểm tra phản hồi hoặc số tiếp nhận, nếu quá hạn chưa có phản hồi thì liên hệ đầu mối trong thông báo thay vì gửi lặp nhiều email; hồ sơ có giấy tờ y tế, tài chính hoặc hoàn cảnh gia đình chỉ được nộp qua kênh chính thức, không đưa bản gốc hoặc dữ liệu nhạy cảm vào chatbot (các yêu cầu này "theo ghi chú tham khảo").
> - Sau bảo lưu/nghỉ học dài hạn, sinh viên vẫn phải thực hiện thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu và không tự động được xếp lớp chỉ vì thời gian bảo lưu đã hết (theo ghi chú tham khảo, phạm vi theo nội dung, không mặc định cho mọi khóa).
> - Lưu ý: Điều 36 Quy chế đào tạo 2025 (ban hành kèm QĐ 5445/QĐ-ĐHBK ngày 28/5/2025, hiệu lực từ HK1 2025-2026) quy định về gia hạn thời gian học tập, thôi học và buộc thôi học đối với học viên thạc sĩ, không phải bảo lưu.

### Câu 3. So sánh bảo lưu và thôi học

#### linear (4.7 s, 6 trích dẫn)

> **Khác nhau cốt lõi: bảo lưu là tạm dừng và còn quay lại được; thôi học là chấm dứt hẳn, đã có quyết định thôi học thì không được tiếp nhận trở lại.**
> 
> | | Bảo lưu (nghỉ học tạm thời) | Thôi học |
> |---|---|---|
> | Bản chất | Tạm dừng học theo quyết định được chấp thuận | Chấm dứt quá trình học tại trường |
> | Điều kiện | Lý do chính đáng (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và có minh chứng | Sinh viên thấy không đủ điều kiện hoặc không muốn tiếp tục học thì làm đơn đề nghị, được xem xét cho thôi |
> | Học phần đã đăng ký | Khi nghỉ có hiệu lực, các học phần đã đăng ký trong kỳ bị hủy và tính học phí theo khoản 4 Điều 9; trường hợp điểm b, c khoản 2 Điều 16 do Giám đốc quyết định việc tính học phí | — |
> | Quay lại học | Có, nhưng phải làm thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu; không tự động được xếp lớp chỉ vì hết thời gian bảo lưu | Không được tiếp nhận trở lại |
> 
> **Thủ tục bảo lưu:** nộp đơn + minh chứng cho chuyên viên Nguyễn Kim Huệ (Ban Đào tạo, phòng 109 nhà C1), email hue.nguyenkim@hust.edu.vn; cần hoàn thành công nợ học phí trước khi nộp đơn. Nếu nghỉ vì lý do sức khỏe, đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu) và giấy tờ minh chứng của cơ sở y tế. Mẫu đơn tải ở mục 23 "[Nghỉ học]" trên [Sổ tay CTSV – Ban Đào tạo hướng dẫn thủ tục, biểu mẫu](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> 
> Lưu ý về nguồn: phần điều kiện, thủ tục và phân biệt ba trạng thái lấy từ tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc; riêng quy định "đã có quyết định thôi học không được tiếp nhận trở lại" và việc hủy học phần/tính học phí khi bảo lưu là Điều 16 Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK). Bạn nên xác nhận lại với Ban Đào tạo trước khi nộp đơn.

#### hybrid (37.1 s, 6 trích dẫn)

> **Khác nhau cốt lõi: bảo lưu là tạm dừng học rồi quay lại được, thôi học là chấm dứt hẳn và không được tiếp nhận trở lại.**
> 
> Theo Quy chế đào tạo 2025 (QĐ 5445/QĐ-ĐHBK, Điều 16 khoản 5): sinh viên tự nguyện thôi học thì làm đơn đề nghị và được xem xét cho thôi; **đã có quyết định cho thôi học thì không được tiếp nhận trở lại**. Còn bảo lưu (nghỉ học tạm thời) chỉ là tạm dừng, khi quay lại phải làm thủ tục tiếp nhận trở lại đúng lịch.
> 
> | | Bảo lưu (nghỉ học tạm thời) | Thôi học |
> |---|---|---|
> | Bản chất | Tạm dừng học theo quyết định được chấp thuận | Chấm dứt quá trình học tại trường |
> | Điều kiện | Lý do chính đáng (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và có minh chứng | Tự nguyện làm đơn, hoặc bị buộc thôi học |
> | Học phần đã đăng ký | Khi nghỉ có hiệu lực, học phần trong kỳ bị hủy và tính học phí theo khoản 4 Điều 9 (trừ các trường hợp điểm b, c khoản 2 Điều 16 do Giám đốc quyết định) | — |
> | Quay lại học | Phải làm thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu; không tự động được xếp lớp | Không được tiếp nhận trở lại |
> | Nơi nộp | Ban Đào tạo, phòng 109 nhà C1; mẫu đơn và đầu mối: chuyên viên Nguyễn Kim Huệ (hue.nguyenkim@hust.edu.vn) | Ban Đào tạo |
> 
> Vài điểm thực tế cho bảo lưu:
> - Cần hoàn thành công nợ học phí trước khi nộp đơn (theo hướng dẫn 2026).
> - Nếu nghỉ vì lý do sức khỏe: đơn cần xác nhận của Trung tâm Y tế Bách khoa (số 5 Tạ Quang Bửu), kèm ảnh giấy tờ của cơ sở y tế nơi điều trị. Đừng tải bệnh án hay giấy tờ y tế vào chat — chỉ mang bản gốc tới Trung tâm Y tế.
> - Mẫu đơn và hướng dẫn nằm ở mục 23 "[Nghỉ học]" trên [Sổ tay CTSV – Ban Đào tạo hướng dẫn thủ tục, biểu mẫu](https://ctsv.hust.edu.vn/so-tay-sv/69/ban-dao-tao-huong-dan-thu-tuc-bieu-mau-thac-mac-ve-hoc-tap-hoc-phi).
> 
> Lưu ý về nguồn: phần điều kiện bảo lưu, phân biệt ba trạng thái và các bước nộp đơn lấy từ **tài liệu tổng hợp tham khảo, chưa đối chiếu văn bản gốc**; riêng khoản 4–5 Điều 16 là trích Quy chế 2025 hiện hành. Bạn nên xác nhận lại với Ban Đào tạo (cô Nguyễn Kim Huệ) trước khi nộp.

#### local (21.5 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> ## Bảo lưu vs. Thôi học
> 
> **Bảo lưu (nghỉ học tạm thời)**
> - Trạng thái tạm dừng học theo quyết định được chấp thuận; sinh viên vẫn cần theo dõi thời hạn và thủ tục trở lại
> - Điều kiện: có lý do chính đáng (sức khỏe, hoàn cảnh gia đình, nghĩa vụ quân sự…) và có minh chứng
> - Thủ tục: nộp đơn + minh chứng tại Ban Đào tạo; dùng đúng mẫu đơn, kiểm tra yêu cầu chữ ký/xác nhận
> - Hướng dẫn 2026 nêu cần hoàn thành công nợ học phí trước khi nộp đơn
> - Khi trở lại học phải làm thủ tục **tiếp nhận trở lại** trước khi bắt đầu học kỳ mục tiêu; không tự động được xếp lớp chỉ vì thời gian bảo lưu đã hết
> 
> **Thôi học**
> - Chấm dứt quá trình học tại trường
> - Các trường hợp: tự nguyện hoặc bị buộc thôi học (cảnh báo mức 3 liên tiếp, hết thời gian đào tạo…)
> - Quy trình: nộp đơn tại Ban Đào tạo; **phải thanh toán hết công nợ** trước khi nhận quyết định thôi học; nhận quyết định và làm thủ tục tại Ban Công tác Sinh viên
> - Việc nhận hồ sơ/giấy tờ khi thôi học có thể phụ thuộc hoàn tất công nợ và thanh toán ra trường
> 
> **Điểm khác biệt chính:** bảo lưu là tạm dừng và có thể quay lại (phải làm thủ tục tiếp nhận trở lại), còn thôi học là chấm dứt quá trình học; cả hai đều gắn với yêu cầu về công nợ

#### global (36.6 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> # So sánh bảo lưu và thôi học
> 
> ## 1. Bảo lưu (nghỉ học dài hạn)
> 
> - Mẫu đơn bảo lưu do Ban Đào tạo ban hành; khi làm hồ sơ cần dùng đúng mẫu và kiểm tra yêu cầu chữ ký/xác nhận (theo ghi chú tham khảo).
> - Dữ liệu về bảo lưu chỉ nói về thủ tục bảo lưu (nghỉ học dài hạn) và tiếp nhận trở lại học tại HUST; nội dung mang nhãn "theo ghi chú tham khảo" có phạm vi theo nội dung từng nguồn, không mặc định áp dụng cho mọi khóa, không xác nhận hiệu lực hiện hành và không nêu mốc thời gian cụ thể.
> - Sau bảo lưu, sinh viên vẫn phải thực hiện thủ tục tiếp nhận trở lại trước khi bắt đầu học kỳ mục tiêu và không tự động được xếp lớp chỉ vì thời gian bảo lưu đã hết (tài liệu tổng hợp tham khảo; không mặc định cho mọi khóa).
> - Trước khi nộp đơn, sinh viên phải xác định đúng loại thủ tục/mẫu đơn, kiểm tra công nợ, học phần đang đăng ký, thời gian hiệu lực của quyết định và yêu cầu xác nhận của khoa/viện; gửi từ email trường cấp, đặt tiêu đề theo mẫu [Hạng mục] MSSV – Họ và tên, lưu lại email/biên nhận, và kiểm tra phản hồi hoặc số tiếp nhận sau khi gửi (tất cả theo ghi chú tham khảo).
> - Nhóm dữ liệu học vụ không nêu chi tiết điều kiện, thời hạn hay hệ quả của việc bảo lưu.
> - Trường hợp duy nhất dữ liệu nhắc tới "bảo lưu" ngoài thủ tục nghỉ học là bảo lưu **điểm** trong Thực tập Doanh nghiệp (TTDN) phạm vi SOICT: điểm TTDN do doanh nghiệp chấm và GVHD xem xét, có thể bảo lưu điểm trong một số trường hợp theo hướng dẫn của đơn vị; đây là bảo lưu điểm, không phải bảo lưu kết quả học tập.
> 
> ## 2. Thôi học
> 
> - Quy chế đào tạo 2025 (ban hành kèm QĐ 5445/QĐ-ĐHBK ngày 28/5/2025, hiệu lực từ HK1 2025-2026, hiện hành) có Điều 36 quy định **gia hạn thời gian học tập, thôi học và buộc thôi học đối với học viên thạc sĩ**.
> - Đối với **sinh viên đại học HUST** theo Quy chế công tác sinh viên: khung xử lý kỷ luật sinh viên 2026 gồm khiển trách, cảnh cáo, đình chỉ học tập có thời hạn và buộc thôi học; văn bản ban hành kèm Quyết định, hiệu lực kể từ ngày ký (chữ ký số ngày 27–28/08/2026), hiện hành, hệ thống hóa các vi phạm tại Điều 6 Quy chế công tác sinh viên 2026 (QĐ 10370/QĐ-ĐHBK) thành 4 nhóm hành vi.
> - Các mức xử lý buộc thôi học nêu cụ thể:
>   - Nhóm I (liêm chính học thuật), mục I.4–I.6 (sử dụng công cụ số/phương tiện công nghệ khi không được phép để chụp đề thi/tra cứu tài liệu; sử dụng AI, công cụ số khi không được phép hoặc không khai báo; dùng phương tiện kỹ thuật truyền tin để nhờ người khác làm hộ bài thi hoặc làm hộ bài thi): lần 1 đình chỉ học tập có thời hạn 1 học kỳ; **lần 2 buộc thôi học**.
>   - Nhóm I, mục I.7–I.9 (thi thay/thi hộ; nhờ làm hộ/thuê làm tiểu luận/đồ án/khóa luận tốt nghiệp hoặc làm hộ/làm thuê; sử dụng văn bằng, chứng chỉ giả): lần 1 đình chỉ học tập có thời hạn (ghi chú: đình chỉ 1 năm học), **lần 2 buộc thôi học**; riêng I.9 trường hợp nghiêm trọng chuyển cơ quan chức năng xử lý theo quy định của pháp luật.
>   - Nhóm IV (an ninh trật tự, pháp luật và tệ nạn xã hội): IV.1 tùy mức độ xử lý từ khiển trách đến buộc thôi học; IV.2 tùy tính chất, mức độ, hậu quả và giá trị thiệt hại, xử lý từ khiển trách đến buộc thôi học và phải bồi thường thiệt hại theo quy định.
>   - Các mục I.1–I.3 chỉ nêu khiển trách/cảnh cáo và chưa áp dụng hình thức kỷ luật CTSV cho lần 1 của I.1 (xử lý theo Quy chế đào tạo).
> - Số lần vi phạm của cùng một hành vi được tính trong **cả khóa học** (không chỉ một năm hoặc một kỳ); việc xác định số lần vi phạm không làm thay đổi hoặc kéo dài thời hạn, hiệu lực của quyết định kỷ luật theo Điều 32 Quy chế công tác sinh viên.
> - Hành vi thuộc Điều 6 nhưng chưa quy định cụ thể trong bảng do Hội đồng kỷ luật sinh viên xem xét, đề xuất xử lý theo Điều 30.
> 
> ## 3. Khác biệt chính và điểm không có trong dữ liệu
> 
> - Bảo lưu trong dữ liệu là **thủ tục hành chính chủ động** (đơn, xác nhận, tiếp nhận trở lại), chưa nêu điều kiện, thời hạn hay hệ quả.
> - Thôi học/buộc thôi học trong dữ liệu được nêu là **hình thức kỷ luật** (đối với sinh viên đại học) hoặc nội dung của Điều 36 Quy chế đào tạo 2025 (đối với học viên thạc sĩ).
> - Dữ liệu **không nêu** điều kiện, thời hạn, hệ quả của việc bảo lưu; **không nêu** mức xử lý cho Nhóm II và Nhóm III; **không nêu** quy định thôi học cho sinh viên đại học ngoài khung kỷ luật, cũng không nêu bảng khung xử lý áp dụng cho học viên thạc sĩ.

### Câu 4. Mối quan hệ giữa cảnh báo học tập và học bổng

#### linear (5.6 s, 12 trích dẫn)

> Mình trả lời theo từng trường hợp bạn nêu:
> 
> **(1) Học bổng khuyến khích học tập (KKHT):** Ngữ cảnh chưa có quy định nào nêu mối liên hệ giữa cảnh báo học tập và việc xét học bổng KKHT. Điều 3 (QĐ học bổng KKHT 2023) chỉ nêu tiêu chuẩn GPA và điểm rèn luyện (loại C: GPA ≥ 2,5, rèn luyện ≥ 65; loại B: GPA ≥ 3,2, rèn luyện ≥ 80; loại A: GPA ≥ 3,6, rèn luyện ≥ 90), không nhắc tới cảnh báo học tập.
> 
> **(2) Học bổng Trần Đại Nghĩa:** Điều 7 khoản 3 Quy định học bổng Trần Đại Nghĩa 2026 (hiệu lực từ HK1 2026-2027, áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học) quy định không xét, cấp học bổng cho người đang trong thời gian bị kỷ luật từ mức cảnh cáo trở lên — đây là kỷ luật, không phải cảnh báo học tập; ngữ cảnh không có điều khoản nào loại trừ người đang bị cảnh báo học tập.
> 
> **(3) Học bổng tài trợ và các học bổng khác:** Chưa có thông tin — tài liệu tổng hợp tham khảo chỉ nêu mỗi học bổng có điều kiện riêng và không dùng điều kiện của học bổng này để kết luận cho học bổng khác, chưa đối chiếu văn bản gốc.
> 
> Bạn đang hỏi cho trường hợp nào — KKHT, Trần Đại Nghĩa, hay một học bổng tài trợ cụ thể?

#### hybrid (32.9 s, 12 trích dẫn)

> Chưa có quy định nào trong ngữ cảnh nói trực tiếp cảnh báo học tập làm mất quyền xét học bổng — mỗi học bổng có điều kiện riêng. Cụ thể từng trường hợp:
> 
> **(1) Học bổng khuyến khích học tập:** Điều 2 và Điều 3 Quy định xét cấp học bổng KKHT 2023 (áp dụng đại học chính quy văn bằng thứ nhất, mọi khóa đang học) chỉ nêu tiêu chuẩn GPA và điểm rèn luyện (loại C: GPA ≥ 2,5 & rèn luyện ≥ 65; loại B: ≥ 3,2 & ≥ 80; loại A: ≥ 3,6 & ≥ 90), không nêu điều kiện về mức cảnh báo học tập. Ngữ cảnh không có quy định riêng gắn cảnh báo học tập với học bổng này.
> 
> **(2) Học bổng Trần Đại Nghĩa:** Điều 7 Quy định học bổng Trần Đại Nghĩa 2026 (áp dụng đại học, thạc sĩ, tiến sĩ, mọi khóa đang học) nêu các trường hợp không xét cấp: không đăng ký học tập tại thời điểm xét; đang bị kỷ luật từ cảnh cáo trở lên; đã nhận học bổng khác bằng tiền mặt trên 10 triệu đồng trong học kỳ xét (với sinh viên); đã được miễn 100% học phí (với một số đối tượng). Cảnh báo học tập không nằm trong danh sách này.
> 
> **(3) Học bổng tài trợ và các học bổng khác:** Chưa có thông tin — tài liệu tổng hợp tham khảo chỉ liệt kê loại học bổng doanh nghiệp, trao đổi sinh viên, ngành Toán, và nói mỗi học bổng có điều kiện riêng, không nêu quy định về cảnh báo học tập.
> 
> Bạn đang hỏi cho học bổng nào trong ba trường hợp trên?

#### local (20.8 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> # Cảnh báo học tập và học bổng
> 
> Dữ liệu truy xuất được **không nêu trực tiếp mối quan hệ giữa cảnh báo học tập và điều kiện xét học bổng**.
> 
> **Điều dữ liệu có đề cập:**
> 
> - Học bổng KKHT xét theo thành tích học tập và rèn luyện của học kỳ chính liền trước.
> - Các trường hợp **không** được xét cấp học bổng KKHT gồm: chịu kỷ luật từ mức khiển trách trở lên; đăng ký học ít hơn 15 tín chỉ tại học kỳ lấy điểm xét (trừ HK1 năm học thứ nhất); đăng ký ít hơn 6 tín chỉ tại học kỳ cấp học bổng; học quá thời gian kế hoạch chuẩn; học chương trình do trường đối tác nước ngoài cấp văn bằng duy nhất. Trong đó **không có** điều kiện trực tiếp về cảnh báo học tập.
> - Về cảnh báo học tập: hệ thống tự thiết lập 3 mức M1, M2, M3 (M0 là bình thường); theo văn bản hướng dẫn, sinh viên bị cảnh báo Mức 3 sẽ không được tiếp tục học tập tại trường, khác với QĐ 5445 (buộc thôi học khi bị cảnh báo mức 3 lần thứ hai liên tiếp). Sinh viên đang bị cảnh báo mức 1, mức 2 có thể được hạ một mức nếu số TC không đạt trong học kỳ ≤ 4.
> 
> **Kết luận:** Không có dữ liệu khẳng định cảnh báo học tập là điều kiện loại trừ hay ảnh hưởng trực tiếp đến xét học bổng; cần hỏi Ban Công tác Sinh viên (phòng 103-104 C1) về thắc mắc học bổng KKHT.

#### global (40.0 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> Dữ liệu hiện có **không nêu mối quan hệ giữa cảnh báo học tập và học bổng**: không có báo cáo nào đề cập cảnh báo học tập, và các dữ liệu về học bổng không nhắc tới cảnh báo học tập.
> 
> Những gì dữ liệu có liên quan đến học bổng:
> 
> - **Phạm vi áp dụng:** Quy định học bổng Trần Đại Nghĩa, hỗ trợ rủi ro đột xuất và hỗ trợ lãi suất vay vốn ban hành ngày 2026-10-02 được mô tả là hiện hành, hiệu lực từ HK1 năm học 2026-2027 theo Điều 15, áp dụng cho đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học, chương trình theo Điều 2; hồ sơ xét học bổng quy định tại Điều 9. Riêng K71 thuộc phạm vi áp dụng K67–K71 của văn bản xét, cấp học bổng Trần Đại Nghĩa học kỳ I năm học 2026-2027, nhưng trạng thái hiệu lực được ghi là chưa xác nhận hiệu lực. Quyết định 10662/QĐ-ĐHBK ngày 30/8/2026 được ghi là văn bản cũ, đã bị Quy định học bổng Trần Đại Nghĩa 2026 thay thế.
> - **Kỳ xét:** Điều 7 quy định xét theo học kỳ đối với các trường hợp tại Điều 5; xét theo học kỳ và cấp theo năm học đối với các trường hợp tại Điều 6; dữ liệu không mô tả chi tiết nội dung Điều 5 và Điều 6.
> - **Hội đồng xét:** Chủ tịch là Phó Giám đốc đại học phụ trách công tác sinh viên, Thường trực là Trưởng ban Công tác sinh viên; Hội đồng làm việc tập thể, biểu quyết theo đa số, số phiếu ngang nhau thì quyết định theo ý kiến Chủ tịch; kết quả xét được trình Giám đốc đại học quyết định.
> - **Hỗ trợ lãi suất vay vốn:** sinh viên được xét, cấp 2 đợt trong năm vào tháng 2 và tháng 8; học viên cao học và nghiên cứu sinh được xét vào tháng 2 hằng năm; mức vay tối đa được hỗ trợ là 75 triệu đồng/kỳ với sinh viên và 200 triệu đồng/năm với học viên cao học, nghiên cứu sinh; chi trả trực tiếp qua Ngân hàng Chính sách xã hội theo Điều 11 khoản 6.
> 
> Các dữ liệu khác được nêu nhưng cũng không gắn với học bổng hay cảnh báo học tập:
> 
> - Đánh giá kết quả rèn luyện: Quy định ban hành ngày 2026-09-08, hiệu lực từ ngày ký, hiện hành, áp dụng cho bậc đại học, tất cả các khóa đang học, chương trình đại học hình thức chính quy văn bằng thứ nhất; Điều 7 quy định xử lý sinh viên xếp loại rèn luyện Yếu hai học kỳ liên tục bằng việc các đơn vị quản lý phối hợp làm rõ nguyên nhân, động viên và tạo điều kiện tham gia hoạt động rèn luyện thích hợp. Dữ liệu khác chỉ nêu Điều 21 (Chương IV) về đánh giá kết quả rèn luyện và Điều 23 về phân loại kết quả rèn luyện, không nêu cảnh báo học tập hay liên hệ với học bổng.
> - Miễn, giảm học phí: Quy định ban hành ngày 2025-10-06, hiệu lực từ ngày ký, áp dụng từ năm học 2025-2026 cho đại học hệ chính quy văn bằng thứ nhất, tất cả các khóa đang học; chỉ nêu nguyên tắc khi học đồng thời nhiều cơ sở/nhiều ngành thì chỉ được miễn, giảm học phí tại một cơ sở giáo dục và một ngành học theo khoản 9, không nêu gì về cảnh báo học tập hay học bổng. Dữ liệu khác về văn bản ngày 06/10/2025 chỉ nêu đối tượng, mức hỗ trợ học tập 100% mức lương cơ sở/người/tháng, 6 tháng/học kỳ và danh mục hồ sơ tại Điều 10, không có nội dung về học bổng hay cảnh báo học tập.
> - Khen thưởng: chỉ nêu Điều 26 và Điều 30 thuộc Chương V (Khen thưởng và kỷ luật sinh viên), Điều 28 về trình tự, thủ tục xét khen thưởng thường xuyên, Điều 33 về Hội đồng khen thưởng và Hội đồng kỷ luật sinh viên, không nêu điều kiện hay mối liên hệ với cảnh báo học tập.
> - Chế độ ưu đãi (Điều 12) và hỗ trợ tài chính (Điều 20: hỗ trợ sinh viên ngành STEM và sinh viên khó khăn vay vốn ngân hàng chính sách xã hội, khai thác nguồn tài trợ, hỗ trợ kinh phí nghiên cứu sáng tạo, khởi nghiệp, trao đổi sinh viên quốc tế và học nâng cao ngoại ngữ), không có nội dung về học bổng hay cảnh báo học tập.
> - Xử lý gian lận thi: sinh viên có hành vi gian lận thi sẽ bị xử lý kỷ luật theo các quy định hiện hành của Bộ GDĐT; quy định tại khoản 7 Điều 4 QĐ 1791/2021, không gắn với học bổng.
> 
> Để xác định mối quan hệ (nếu có) giữa cảnh báo học tập và học bổng, cần dữ liệu về điều kiện, tiêu chuẩn xét học bổng cũng như quy định về cảnh báo học tập — cả hai đều không có trong dữ liệu được cung cấp.

### Câu 5. Trường có những loại học bổng nào?

#### linear (4.9 s, 12 trích dẫn)

> Trường có mấy nhóm học bổng chính, mỗi nhóm một quy định riêng:
> 
> **(1) Học bổng khuyến khích học tập (KKHT)** — xét theo từng học kỳ chính dựa trên thành tích học tập và rèn luyện của học kỳ liền trước, có 3 mức: loại C (bằng tổng học phí các học phần tính GPA), loại B (1,2 lần loại C), loại A (1,5 lần loại C). Áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học (Điều 2 Quy định xét cấp học bổng KKHT 2023).
> 
> **(2) Học bổng Trần Đại Nghĩa** — xét theo học kỳ (hoặc theo năm học với một số đối tượng), mức 50% hoặc 100% học phí tùy nhóm đối tượng; riêng nhóm xét theo Điều 6 có mức 50 triệu và 25 triệu đồng/năm học. Áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, học viên cao học và nghiên cứu sinh (Điều 2, Điều 8 Quy định học bổng Trần Đại Nghĩa 2026). Lưu ý: đợt xét học kỳ 2026.1 cho K67–K71 đã hết hạn (mốc cuối 09/10/2026), hiện chưa có thông tin về đợt tiếp theo.
> 
> **(3) Các học bổng khác** — theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc của Trường): học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học (Chương trình trọng điểm quốc gia). Bạn nên xác nhận lại với Ban Công tác sinh viên.
> 
> Bạn đang quan tâm loại nào — KKHT, Trần Đại Nghĩa hay học bổng doanh nghiệp?

#### hybrid (25.7 s, 12 trích dẫn)

> Trường có mấy nhóm học bổng chính, tùy trường hợp bạn hỏi:
> 
> **(1) Học bổng khuyến khích học tập (KKHT)** — áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, mọi khóa đang học: xét theo từng học kỳ chính dựa trên thành tích học tập và rèn luyện của học kỳ liền trước, có 3 mức A/B/C (Điều 2 Quy định xét cấp học bổng KKHT 2023).
> 
> **(2) Học bổng Trần Đại Nghĩa** — áp dụng cho đại học, thạc sĩ, tiến sĩ theo Điều 2 Quy định học bổng Trần Đại Nghĩa 2026: mức 50% và 100% học phí (có trường hợp 100%, và với đối tượng Điều 6 là 50/25 triệu đồng/năm học) — Điều 8. Riêng đợt xét HK 2026.1 thì thông báo áp dụng cho K67–K71 đã hết hạn (hạn cuối 09/10/2026), chưa có thông tin về đợt tiếp theo.
> 
> **(3) Học bổng tài trợ và các học bổng khác** — theo tài liệu tổng hợp tham khảo (chưa đối chiếu văn bản gốc), có học bổng doanh nghiệp (Samsung, EVN, Goertek, Viettel, VNPT, Mitsubishi…), học bổng trao đổi sinh viên (tối đa 30 triệu đồng), học bổng ngành Toán học; nên xác nhận lại với Ban Công tác sinh viên.
> 
> Bạn đang quan tâm loại nào — KKHT theo kết quả học kỳ, Trần Đại Nghĩa, hay học bổng tài trợ?

#### local (21.0 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> ## Các loại học bổng tại ĐHBK Hà Nội (theo dữ liệu truy xuất)
> 
> **Học bổng khuyến khích học tập (KKHT)**
> - Cấp theo từng học kỳ chính, căn cứ thành tích học tập và rèn luyện của học kỳ chính liền trước; quỹ bằng 8% học phí của học kỳ lấy điểm xét cấp.
> - Có 3 mức: loại khá (C) bằng tổng học phí các học phần tính GPA; loại giỏi (B) bằng 1,2 lần loại C; loại xuất sắc (A) bằng 1,5 lần loại C.
> - Xét theo khóa, ngành đào tạo, từ loại A đến loại C, từ GPA cao xuống thấp cho đến khi hết quỹ; không áp dụng với học viên CTĐT kỹ sư chuyên sâu.
> 
> **Học bổng Trần Đại Nghĩa (HK2026.1)**
> - Có các mức theo nhóm: Nhóm 1 – 50% hoặc 100% học phí các học phần HK2026.1; Nhóm 2 – 50% hoặc 100% học phí các học phần HK2025.2; Nhóm 4 – 5 triệu đồng và 10 triệu đồng.
> 
> **Học bổng tài trợ**
> - Học bổng tài trợ từ các tổ chức, cá nhân trong và ngoài nước do Ban Công tác sinh viên tổ chức khai thác, xét, cấp ở cấp Đại học.
> - Học bổng trao đổi, học bổng gắn kết quê hương: thuộc phạm vi hồ sơ, quy trình xét cấp, điều kiện và chi trả do Ban Công tác Sinh viên thực hiện.
> 
> **Các học bổng khác**
> - Học bổng dành cho người học đang học tập tại ĐHBK Hà Nội (lưu học sinh được xét/đăng ký xét theo khoản 7 Điều 4 Quy định quản lý và hỗ trợ lưu học sinh 2025) – nguồn không nêu tên học bổng cụ thể.
> 
> *Lưu ý:* dữ liệu không nêu giá trị hay tiêu chí của học bổng tài trợ và học bổng từ nguồn kinh phí tự có.

#### global (53.7 s, 0 trích dẫn)

> _Tổng hợp tự động từ đồ thị tri thức (GraphRAG), chưa đối chiếu với văn bản gốc và không có trích dẫn. Hãy xác nhận số liệu, thời hạn với đơn vị phụ trách._
> 
> # Các loại học bổng của Đại học Bách khoa Hà Nội
> 
> Dữ liệu không nêu một danh mục đầy đủ các loại học bổng của Trường; các loại được đề cập gồm:
> 
> ## 1. Học bổng Trần Đại Nghĩa
> - Thuộc Quy định học bổng Trần Đại Nghĩa, hỗ trợ khó khăn rủi ro đột xuất và hỗ trợ lãi suất vay vốn ban hành ngày 02/10/2026, hiện hành, hiệu lực từ học kỳ 1 năm học 2026-2027 (Điều 15); áp dụng cho người học đại học, thạc sĩ, tiến sĩ, tất cả các khóa đang học, chương trình áp dụng xác định theo Điều 2.
> - Quy định có nêu học bổng Trần Đại Nghĩa tại Điều 9, với hai mẫu đơn Phụ lục I và Phụ lục II là mẫu đơn đăng ký xét, cấp học bổng; dữ liệu không chứa thông tin chi tiết về học bổng này (Điều 9).
> - Nếu sinh viên đã nhận học bổng khuyến khích học tập có giá trị trên 10 triệu đồng trong HK2026.1 thì không được xét học bổng Trần Đại Nghĩa HK2026.1.
> - Dữ liệu khác chỉ nêu học bổng Trần Đại Nghĩa học kỳ I năm học 2026-2027 có phạm vi áp dụng K67–K71; văn bản xét, cấp này được ghi trạng thái là chưa xác nhận hiệu lực.
> - Quyết định 10662/QĐ-ĐHBK ngày 30/8/2026 là văn bản cũ, đã bị Quy định học bổng Trần Đại Nghĩa 2026 thay thế.
> 
> ## 2. Học bổng khuyến khích học tập
> - Theo Quy định xét cấp học bổng khuyến khích học tập ngày 2023-07-18, hiện hành, hiệu lực từ đợt xét cấp HK1 năm học 2023-2024, áp dụng cho sinh viên đại học chính quy văn bằng thứ nhất, tất cả các khóa đang học.
> - Cấp theo từng học kỳ chính, căn cứ thành tích học tập và rèn luyện của học kỳ chính liền trước, có 3 mức A, B, C và quỹ bằng 8% học phí của học kỳ lấy điểm xét cấp; xét theo khóa và ngành đào tạo, đến khi hết quỹ; điểm chuẩn từng mức công bố theo khóa, ngành đào tạo.
> - Việc xét, cấp do Hội đồng xét, cấp học bổng và Ban Công tác Sinh viên tổ chức thực hiện; Hội đồng do Giám đốc HUST quyết định thành lập, Chủ tịch là thành viên Ban Giám đốc, Ủy viên thường trực là Trưởng Phòng/Ban chức năng Công tác sinh viên.
> - Theo Hướng dẫn học KSCS đặc thù (180 TC), học bổng KKHT ở bậc cử nhân không sử dụng điểm các học phần bậc kỹ sư chuyên sâu đặc thù, và hướng dẫn này không áp dụng với người học (là học viên) theo CTĐT kỹ sư chuyên sâu; lưu ý hướng dẫn này chưa xác nhận hiệu lực.
> 
> ## 3. Học bổng hằng tháng cho sinh viên khuyết tật
> - Theo QĐ 6126/QĐ-ĐHBK ngày 2023-07-28: học bổng hằng tháng cho sinh viên khuyết tật thuộc hộ nghèo hoặc cận nghèo, mức 80% mức lương cơ sở/tháng, trong 12 tháng/năm học; phạm vi đại học, không nêu riêng khóa, chương trình hoặc hệ chính quy; dữ liệu ghi nhận "chưa xác nhận hiệu lực".
> 
> ## Nội dung liên quan không phải học bổng
> - Hỗ trợ khó khăn rủi ro đột xuất (Chương III Quy định ngày 02/10/2026): xét cấp thường xuyên, kịp thời cho người học có hoàn cảnh kinh tế gia đình khó khăn thuộc một trong ba nhóm đối tượng theo Điều 10 khoản 1: (a) mắc bệnh hiểm nghèo, bệnh nan y phải điều trị thường xuyên; (b) gặp tai nạn ở mức độ nặng và phải điều trị dài ngày trong bệnh viện; (c) gia đình gặp thiên tai, dịch bệnh hoặc hỏa hoạn.
> - Hỗ trợ lãi suất vay vốn Ngân hàng Chính sách xã hội (Điều 11): người học có hoàn cảnh khó khăn đáp ứng điều kiện tại khoản 2 Điều 5, khoản 2 và khoản 3 Điều 6, đã vay vốn theo Quyết định 157/2007/QĐ-TTg ngày 27/9/2007 (và/hoặc các quyết định sửa đổi, bổ sung, thay thế) HOẶC Quyết định 29/2025/QĐ-TTg ngày 28/8/2025; sinh viên được xét, cấp 2 đợt trong năm vào tháng 2 và tháng 8; học viên cao học và nghiên cứu sinh được xét vào tháng 2 hằng năm; mức vay tối đa được hỗ trợ là 75 triệu đồng/kỳ với sinh viên và 200 triệu đồng/năm với học viên cao học, nghiên cứu sinh.
> - Quy định miễn, giảm học phí, hỗ trợ chi phí học tập, hỗ trợ học tập ban hành ngày 2025-10-06, hiệu lực từ ngày ký và áp dụng từ năm học 2025-2026 cho đại học hệ chính quy văn bằng thứ nhất, tất cả các khóa đang học; đây là miễn, giảm và hỗ trợ, không phải học bổng.
> - Chính sách học bổng của Nhà nước theo Nghị định số 179/2026/NĐ-CP được nêu trong Thông báo xét tuyển sinh viên vào các CTĐT tài năng tích hợp Cử nhân – Thạc sĩ khóa K71 ngày 15/08/2026.


## Nhận xét (đọc tay, chưa chấm điểm)

- **linear và hybrid** bám đoạn văn bản, có số Điều và trích dẫn, có nhắc đợt học bổng đã hết hạn. Ở 5 câu này hybrid
  chậm hơn khoảng 20 giây.
- **local** trả lời gọn, nhưng câu 2 nêu "thường không quá 2 năm liên tục": tìm theo vài cụm từ trong `input/` không
  thấy quy định này. Coi là chưa có căn cứ.
- **global** hợp câu tổng quan (câu 1, 5). Với câu hỏi cụ thể thì kém: câu 2 nói không có điều kiện bảo lưu, trong khi
  linear tìm được.
- local và global nêu đợt học bổng 2026.1 mà không nói đã hết hạn, và còn chữ nội bộ của đồ thị ("dữ liệu",
  "mục 1934", "ghi chú biên tập").
- Router trên `evals/regulations/search_modes.jsonl` (18 câu do người viết mã tự đặt): bắt đúng 6/10 câu toàn cảnh,
  5/8 câu quan hệ; câu trượt đều rơi vào hybrid. Câu "…hỗ trợ tài chính…" trượt vì router bỏ dấu nên "tài" trùng từ
  tra cứu "tải" (lỗi có sẵn, chưa sửa).

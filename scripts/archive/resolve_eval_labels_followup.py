"""Map the remaining 20 legacy eval labels after reviewing commit 342b4e8."""

import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]
QD = "qd5445-2025"


def article(number, title):
    return {"source_id": QD, "section": f"Điều {number} — QĐ 5445/QĐ-ĐHBK: {title}"}


DECISIONS = {
    ("hv001", "kb_01_quy_che_01.md"): ([article(10, "Đăng ký học tập chương trình đại học"), article(19, "Cảnh báo học tập và buộc thôi học")], "Điều 10 nêu giới hạn 24/12 TC và kỳ hè 8 TC; Điều 19 nêu giới hạn khi cảnh báo. Mốc Elitech 28 TC của bản cũ không có trong Điều 10."),
    ("hv002", "kb_01_quy_che_01.md"): ([article(9, "Học phí"), article(10, "Đăng ký học tập chương trình đại học")], "Điều 9 khoản 3 quy định 7 tuần và mức 50%; Điều 10 khoản 3 quy định đề nghị rút học phần."),
    ("hv003", "kb_01_quy_che_02.md"): ([article(5, "Điểm học phần")], "Điều 5 khoản 6 có toàn bộ bảng quy đổi điểm chữ và thang 4."),
    ("hv004", "kb_01_quy_che_02.md"): ([article(5, "Điểm học phần"), article(7, "Số tín chỉ tích lũy, điểm trung bình tích lũy")], "Điều 5 khoản 8 chọn điểm cao nhất khi học lại; Điều 7 khoản 2–3 định nghĩa GPA và CPA."),
    ("hv008", "kb_06_datn_tot_nghiep_09.md"): ([{"source_id": "hd-datn-soict-2025", "section": "Điều kiện và nơi kiểm tra"}, article(13, "Đồ án/khóa luận tốt nghiệp đại học")], "Thông báo SoICT đã đối chiếu nêu điều kiện ĐATN từ 2025.2; Điều 13 quy định điều kiện học phần."),
    ("hv010", "kb_01_quy_che_01.md"): ([{"source_id": "S049", "section": "2. Đăng nhập các hệ thống học tập"}], "Hướng dẫn hệ thống hiện có nêu Office 365 do HUST cấp; QĐ 5445 không quy định tài khoản đăng nhập."),
    ("cb002", "kb_01_quy_che_01.md"): ([article(19, "Cảnh báo học tập và buộc thôi học")], "Điều 19 khoản 1 điểm d–đ quy định hai cách hạ mức cảnh báo."),
    ("cb003", "kb_01_quy_che_01.md"): ([article(19, "Cảnh báo học tập và buộc thôi học")], "Điều 19 khoản 2 quy định tối đa 14 TC cho CTĐT chuẩn và 18 TC cho ELITECH/hợp tác quốc tế khi bị hạn chế."),
    ("cb003", "kb_06_datn_tot_nghiep_06.md"): ([article(19, "Cảnh báo học tập và buộc thôi học")], "Nội dung 14 TC của ghi chú S040 được Điều 19 khoản 2 xác nhận với CTĐT chuẩn."),
    ("cb004", "kb_01_quy_che_02.md"): ([article(19, "Cảnh báo học tập và buộc thôi học"), article(16, "Nghỉ học tạm thời và tự nguyện thôi học")], "Điều 19 khoản 3 quy định buộc thôi học vì kết quả học tập; Điều 16 khoản 2 điểm d bổ sung trường hợp nghỉ quá 04 học kỳ."),
    ("cb004", "kb_05_bao_luu_thoi_hoc_03.md"): ([article(19, "Cảnh báo học tập và buộc thôi học")], "Ghi chú S040 về cảnh báo mức 3 lần hai được Điều 19 khoản 3 thay thế."),
    ("pk001", "kb_01_quy_che_02.md"): ([article(6, "Hoãn thi, miễn thi, phúc tra và khiếu nại điểm")], "Điều 6 khoản 4 quy định hạn 7 ngày từ khi điểm cập nhật vào tài khoản."),
    ("pk002", "kb_01_quy_che_02.md"): ([article(6, "Hoãn thi, miễn thi, phúc tra và khiếu nại điểm")], "Điều 6 khoản 4 loại học phần thi vấn đáp hoặc đánh giá trước hội đồng."),
    ("pk003", "kb_01_quy_che_02.md"): ([{"source_id": "S014", "section": "Quy trình"}], "Điều 6 không nêu nơi nhận; section Quy trình của S014 nêu nộp đơn tại đơn vị quản lý học phần, không nộp Ban Đào tạo."),
    ("pk003", "kb_06_datn_tot_nghiep_02.md"): ([{"source_id": "S014", "section": "Quy trình"}], "Ghi chú S006 và section Quy trình S014 cùng nêu đầu mối nhận đơn; chưa có Điều QĐ 5445 ghi đầu mối."),
    ("bl001", "kb_05_bao_luu_thoi_hoc_02.md"): ([article(16, "Nghỉ học tạm thời và tự nguyện thôi học"), {"source_id": "S011", "section": "1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục"}], "Điều 16 quy định điều kiện, thời hạn nghỉ và trở lại; thủ tục nộp đơn chi tiết còn ở S011."),
    ("bl002", "kb_05_bao_luu_thoi_hoc_02.md"): ([article(9, "Học phí"), {"source_id": "S011", "section": "2. Thôi học / Thủ tục"}], "Điều 9 quy định nghĩa vụ học phí; S011 nêu thanh toán công nợ trước khi nhận quyết định thôi học."),
    ("tn001", "kb_06_datn_tot_nghiep_05.md"): ([article(14, "Đăng ký tốt nghiệp đại học"), {"source_id": "S040", "section": "Xét tốt nghiệp (từ 2025)"}], "Điều 14 khoản 1 xác nhận 03 đợt; ghi chú S040 là nguồn hiện có cho câu không có đợt bổ sung."),
    ("ng008", "kb_10_tan_sinh_vien_03.md"): ([{"source_id": "qd10728-2025", "section": "Điều 2 — QĐ 10728/QĐ-ĐHBK: Phân loại trình độ đầu vào và phân lớp học ngoại ngữ cơ bản"}], "Điều 2 khoản 2 yêu cầu chứng chỉ quốc tế của ngôn ngữ tương ứng cho CTĐT có chuẩn khác tiếng Anh."),
    ("hs001", "kb_16_ho_so_giay_to_03.md"): ([{"source_id": "S016", "section": "2. Mất thẻ sinh viên"}], "Nguồn hiện có về thủ tục mất thẻ là S016; chưa có toàn văn HUST đã đối chiếu cho thủ tục này."),
}

ANSWER_CORRECTIONS = {
    "hv001": "Điều 10: học kỳ chính tối đa 24 TC, tối thiểu 12 TC khi không bị cảnh báo; không áp dụng ngưỡng tối thiểu cho năm cuối; học kỳ hè tối đa 8 TC. Điều 19: khi bị hạn chế, CTĐT chuẩn 8–14 TC, ELITECH/hợp tác quốc tế 8–18 TC.",
    "hv002": "Điều 9 khoản 3: người học CTĐT cử nhân/kỹ sư rút học phần trong 7 tuần đầu và được giải quyết thì đóng 50% học phí; rút trong tuần đầu học kỳ 2 thì không phải đóng; không áp dụng học kỳ hè. Điều 10 khoản 3 cho phép đề nghị rút sau điều chỉnh đăng ký.",
    "cb003": "Điều 19 khoản 2: khi bị hạn chế đăng ký vì cảnh báo từ mức 2 trở lên tại học kỳ 1, CTĐT chuẩn tối đa 14 TC và tối thiểu 8 TC; ELITECH/hợp tác quốc tế tối đa 18 TC và tối thiểu 8 TC.",
    "cb004": "Điều 19 khoản 3: cảnh báo mức 3 lần thứ hai liên tiếp, hoặc chậm tiến độ quá thời gian cho phép/không còn khả năng tốt nghiệp trong thời gian cho phép. Điều 16 khoản 2 điểm d còn nêu nghỉ tạm thời vì lý do khác quá 04 học kỳ chính.",
    "bl001": "Điều 16: phải có quyết định cho phép nghỉ tạm thời, phân biệt thời hạn theo lý do; lý do khác sức khỏe hoặc điều động phải học ít nhất một học kỳ, nghỉ tối đa 04 học kỳ chính; nộp đơn trở lại chậm nhất 1 tuần trước học kỳ. Thủ tục nộp đơn chi tiết tra hướng dẫn đúng đợt.",
}


def main():
    paths = list((ROOT / "evals/regulations").glob("*.jsonl"))
    rows_by_path = {path: [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()] for path in paths}
    report_path = ROOT / "reports/corpus_eval_label_decisions.md"
    report = report_path.read_text(encoding="utf-8").splitlines()
    changed = 0
    for key, (references, reason) in DECISIONS.items():
        matches = [(path, row) for path, rows in rows_by_path.items() for row in rows if row["id"] == key[0] and key[1] in row.get("unmapped_expected_sources", [])]
        assert len(matches) == 1, key
        _, row = matches[0]
        if row["id"] in ANSWER_CORRECTIONS:
            row["expected_answer"] = ANSWER_CORRECTIONS[row["id"]]
        field = "acceptable_sources" if "acceptable_sources" in row else "expected_sources"
        for ref in references:
            if ref not in row[field]:
                row[field].append(ref)
        row["unmapped_expected_sources"].remove(key[1])
        if not row["unmapped_expected_sources"]:
            del row["unmapped_expected_sources"]
        prefix = f"| {key[0]} | {key[1]} |"
        match = [index for index, line in enumerate(report) if line.startswith(prefix)]
        assert len(match) == 1, key
        ref_text = "<br>".join(f"{ref['source_id']}: {ref['section']}" for ref in references)
        report[match[0]] = f"{prefix} {ref_text} | {reason} |"
        changed += 1
    for path, rows in rows_by_path.items():
        path.write_text("".join(json.dumps(row, ensure_ascii=False) + "\n" for row in rows), encoding="utf-8")
    report[2] = "Đã đọc nhãn cũ tại commit `342b4e8`, câu hỏi và nội dung hiện hành. Toàn bộ 28 nhãn đã được ánh xạ; các giá trị cũ không khớp toàn văn được ghi tại từng dòng."
    report_path.write_text("\n".join(report) + "\n", encoding="utf-8")
    print(f"Resolved {changed} remaining labels; unresolved 0")


if __name__ == "__main__":
    main()

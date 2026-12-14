"""Seed the offline coverage checklist from the HUST inventory and known gaps."""

import json
from pathlib import Path
import re

import yaml
from scripts.rebuild_input import fold

ROOT = Path(__file__).resolve().parents[1]

P0 = [
    ("fee-table-2026", "Bảng mức tiền học phí QĐ 12006 năm học 2026–2027", ["11_hoc_phi"]),
    ("foreign-appendix-i-k70", "Phụ lục I QĐ 10728 về ngoại ngữ K70", ["09_ngoai_ngu"]),
    ("foreign-k71", "Quy định ngoại ngữ K71 và phụ lục", ["09_ngoai_ngu"]),
    ("training-2023", "Quy chế đào tạo 2023 cho khóa còn áp dụng", ["01_quy_che"]),
    ("student-affairs-2026", "Quy chế công tác sinh viên 2026", ["14_ky_luat"]),
    ("discipline-frame", "Khung hình thức kỷ luật sinh viên", ["14_ky_luat"]),
    ("conduct-score", "Quy định và khung điểm rèn luyện", ["13_ren_luyen"]),
    ("scholarship-kkht", "Quy định học bổng khuyến khích học tập", ["12_hoc_bong"]),
    ("fee-relief", "Miễn giảm học phí và hỗ trợ chi phí học tập", ["11_hoc_phi"]),
    ("credit-recognition", "Quy định công nhận tín chỉ và chuyển đổi học phần", ["01_quy_che", "07_chuong_trinh"]),
]
P1 = [
    ("foreign-k68-k65", "Quy định ngoại ngữ K68 và K65", ["09_ngoai_ngu"]),
    ("scholarship-tdn", "Học bổng Trần Đại Nghĩa", ["12_hoc_bong"]),
    ("online-exam", "Quy định tổ chức thi trực tuyến", ["03_diem_va_danh_gia"]),
    ("online-teaching", "Quy định dạy học trực tuyến", ["03_diem_va_danh_gia"]),
    ("external-internship", "Hướng dẫn thực tập ngoài Đại học", ["24_thuc_tap"]),
    ("credential-confirmation", "Xác nhận văn bằng, chứng chỉ và kết quả học tập", ["16_ho_so_giay_to"]),
    ("ects", "Hướng dẫn quy đổi tín chỉ ECTS", ["07_chuong_trinh"]),
    ("kscs-credit", "Công nhận học phần chương trình KSCS", ["07_chuong_trinh"]),
    ("thesis-registration", "Đăng ký đồ án tốt nghiệp", ["06_datn_tot_nghiep"]),
    ("graduation-check", "Kiểm tra điều kiện tốt nghiệp", ["06_datn_tot_nghiep"]),
    ("grade-correction", "Đính chính và sửa sai điểm thi", ["04_phuc_khao"]),
    ("degree-copy", "Cấp bản sao văn bằng", ["16_ho_so_giay_to"]),
    ("degree-collection", "Nhận bằng tốt nghiệp", ["16_ho_so_giay_to"]),
    ("gdqp", "Miễn, hoãn và học bù GDQP-AN", ["32_gdqp_gdtc"]),
    ("gdtc-fee", "Mức học phí GDTC", ["32_gdqp_gdtc", "11_hoc_phi"]),
    ("foreign-student", "Quản lý, hỗ trợ sinh viên nước ngoài", ["26_trao_doi_quoc_te"]),
    ("forms", "Danh mục biểu mẫu sinh viên", ["16_ho_so_giay_to"]),
]
IMPORTED = {
    "5445/QĐ-ĐHBK": "qd5445-2025", "10728/QĐ-ĐHBK": "qd10728-2025",
    "12006/QĐ-ĐHBK": "qd12006-2026", "7737/QĐ-ĐHBK": "qd7737-2024",
}


def infer_topics(title):
    key = fold(title)
    rules = [
        ("09_ngoai_ngu", ("ngoai ngu", "tieng anh", "chung chi")),
        ("11_hoc_phi", ("hoc phi", "mien giam", "chi phi hoc tap")),
        ("12_hoc_bong", ("hoc bong",)),
        ("13_ren_luyen", ("ren luyen",)),
        ("14_ky_luat", ("ky luat", "cong tac sinh vien", "liem chinh")),
        ("32_gdqp_gdtc", ("gdqp", "gdtc", "quoc phong")),
        ("07_chuong_trinh", ("kscs", "ky su chuyen sau", "tin chi", "ects", "chuong trinh")),
        ("06_datn_tot_nghiep", ("tot nghiep", "do an")),
        ("03_diem_va_danh_gia", ("diem", "thi truc tuyen", "danh gia")),
        ("24_thuc_tap", ("thuc tap",)),
        ("16_ho_so_giay_to", ("van bang", "ban sao", "giay xac nhan", "bieu mau")),
        ("19_nha_o", ("ky tuc xa", "nha o")),
        ("20_bhyt", ("bhyt", "bao hiem y te")),
        ("33_sau_dai_hoc", ("thac si", "tien si", "cao hoc")),
    ]
    return [topic for topic, words in rules if any(word in key for word in words)] or ["01_quy_che"]


def main():
    requirements = []
    for priority, entries in (("P0", P0), ("P1", P1)):
        for rid, title, topics in entries:
            requirements.append(dict(id=rid, title=title, topics=topics, priority=priority,
                                     status="todo", source_id=None, reason=None))
    report = (ROOT / "reports/corpus_coverage_hust.md").read_text(encoding="utf-8")
    inventory = report.split("## Danh mục văn bản tìm thấy", 1)[1].split("## Lượt bổ sung", 1)[0]
    for index, match in enumerate(re.finditer(r"(?m)^\|\s*\d+\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*(.+?)\s*\|\s*\[.+?\]\((https?://[^)]+)\)\s*\|$", inventory), 1):
        title = re.sub(r"\[([^]]+)\]\([^)]+\)", r"\1", match[1]).strip()
        sid = next((value for number, value in IMPORTED.items() if number in match[2]), None)
        postgrad_only = (title.startswith("[ĐTSĐH]") or
                         "học bổng cao học" in title.casefold() or
                         "học viên cao học" in title.casefold())
        status = "imported" if sid else "not_applicable" if postgrad_only else "todo"
        reason = ("Tên văn bản chỉ nêu đối tượng sau đại học; Quy chế đào tạo QĐ 5445 Điều 1 tách bậc đào tạo, "
                  "Điều 47–48 không mở rộng đối tượng sang sinh viên đại học. Vẫn giữ trong danh mục nguồn."
                  if postgrad_only else None)
        requirements.append(dict(id=f"inventory-{index:03d}", title=title,
                                 topics=["33_sau_dai_hoc"] if postgrad_only else infer_topics(title), priority="P2",
                                 status=status, source_id=sid, reason=reason,
                                 url=match[4], decision_number=match[2], year=match[3]))
    requirements.append(dict(id="integrity-qd12333", title="Quy định liêm chính học thuật 2025",
                             topics=["14_ky_luat"], priority="P2", status="imported",
                             source_id="qd12333-2025", reason=None))
    review = (ROOT / "data/corpus_review/review.md").read_text(encoding="utf-8")
    for index, heading in enumerate(re.findall(r"(?m)^## (.+)$", review), 1):
        requirements.append(dict(id=f"review-{index:02d}", title=heading,
                                 topics=infer_topics(heading), priority="P2", status="todo", source_id=None, reason=None))
    manifest = json.loads((ROOT / "reports/input_rebuild_manifest.json").read_text(encoding="utf-8"))
    topics = json.loads((ROOT / "config/corpus_topics.json").read_text(encoding="utf-8"))
    verified_topics = {row["topic"] for row in manifest["sections"] if row["status"] == "indexed" and not row["source_id"].startswith("S")}
    for topic in topics:
        if topic not in verified_topics:
            requirements.append(dict(id=f"topic-{topic}", title=f"Nguồn đối chiếu cho {topics[topic]['title']}",
                                     topics=[topic], priority="P2", status="todo", source_id=None, reason=None))
    for topic in ("30_hoc_phan_soict", "31_hoc_phan_fami"):
        requirements.append(dict(id=f"course-{topic}", title=f"Đề cương học phần {topics[topic]['title']}",
                                 topics=[topic], priority="P2", status="todo", source_id=None, reason=None))
    (ROOT / "config/corpus_requirements.yaml").write_text(
        yaml.safe_dump({"schema_version": 1, "requirements": requirements}, allow_unicode=True, sort_keys=False), encoding="utf-8")
    print(f"Seeded {len(requirements)} requirements")


if __name__ == "__main__":
    main()

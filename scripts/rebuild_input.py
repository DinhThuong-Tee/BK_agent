"""Rebuild the indexed corpus from an immutable archive and reviewed updates.

Dry preparation is the default. --publish replaces only verified archived .md
files after the draft, token limits and archive hashes have been checked.
"""

import argparse
from collections import Counter, defaultdict
from dataclasses import dataclass
import hashlib
import json
import math
import os
from pathlib import Path
import re
import shutil
import unicodedata

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = ROOT / "data/input_archive/original_20261022"
RELEASE = "2026-10-22"


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def token_chunk_count(length, size, overlap):
    if not 0 <= overlap < size:
        raise ValueError("overlap must be smaller than size")
    return max(1, 1 + math.ceil(max(0, length - size) / (size - overlap)))


def fold(text):
    return "".join(c for c in unicodedata.normalize("NFD", text.casefold().replace("đ", "d"))
                   if unicodedata.category(c) != "Mn")


def frontmatter(text):
    import yaml
    match = re.match(r"\A---\s*\n(.*?)\n---\s*\n", text, re.S)
    return (yaml.safe_load(match[1]) or {}, text[match.end():]) if match else ({}, text)


@dataclass
class Section:
    heading: str
    body: str
    root_title: str = ""
    local_heading: str = ""


def sections(text):
    """Keep heading ancestry so e.g. a fee table retains its programme scope."""
    matches = list(re.finditer(r"^(#{1,6})\s+(.+)$", text, re.M))
    trail = []
    result = []
    for i, match in enumerate(matches):
        depth = len(match[1])
        trail = [(n, title) for n, title in trail if n < depth]
        trail.append((depth, match[2].strip()))
        body = text[match.end():matches[i + 1].start() if i + 1 < len(matches) else len(text)].strip()
        if body:
            result.append(Section(" / ".join(title for _, title in trail), body,
                                  trail[0][1], " / ".join(title for _, title in trail[1:]) or trail[0][1]))
    if not matches and text.strip():
        result.append(Section("Nội dung", text.strip()))
    return result


def clean_body(text, keep_links=False):
    """Body text for the index.

    Archive notes (THAM_KHAO) drop their URLs: those are source lists, kept in the source registry.
    Official sources keep them (keep_links=True): a form or portal address is the answer a student
    needs ("mẫu đơn phúc tra lấy ở đâu"), so "tại đây (https://…)" must reach the chatbot.
    """
    if keep_links:
        text = re.sub(r"\[([^\]]+)\]\((https?://[^\s)]+)\)", r"\1 (\2)", text)
    else:
        text = re.sub(r"\[([^\]]+)\]\(https?://[^\s)]+\)", r"\1", text)
        text = re.sub(r"<?https?://[^\s<>]+>?", "", text)
    text = text.replace("tạch", "không đạt")
    text = re.sub(r"(?m)^- Từ 2025:\s*\n", "", text)
    text = "\n".join(line.rstrip() for line in text.splitlines())
    return re.sub(r"\n{3,}", "\n\n", text).strip()


K71 = "quy định ngoại ngữ K71 (hd-ngoaingu-k71-2026), K70 (qd10728-2025), K68 (hd-ngoaingu-k68-2024)"
BDT = ("Đã thay bằng bảng thủ tục Ban Đào tạo cập nhật 17/10/2026 (hd-thu-tuc-ban-dao-tao-2026, phòng 109 nhà C1; "
       "văn bản ngày 29/7/2026 ghi phòng 106–108 và 202 nhà C1)")
# Archive sections that were held for review and are now replaced by official texts in the corpus
# (checked 14/11/2026, see notes/nhat-ky.md). Keys: (stem, heading prefix); matched on fold().
REVIEWED_SUPERSEDED = [
    ("faq_bao_luu_thoi_hoc", "FAQ Bảo lưu & Thôi học / 1. Bảo lưu (Nghỉ học tạm thời) / Thời gian tối đa",
     "Đã thay bằng QĐ 5445 Điều 16 khoản 2 (tối đa 04 học kỳ chính); ghi chú cũ 'thường không quá 2 năm liên tục' "
     "không khớp văn bản gốc (2026-11-23)."),
    ("cac_loai_chuong_trinh", "Các loại Chương trình Đào tạo tại HUST / 1. Chương trình Chuẩn",
     f"Đã thay bằng QĐ 5445 Điều 13 (12–24 TC/học kỳ), QĐ 12006 (học phí 2026–2027) và {K71}. Ghi chú cũ ghi "
     "'Bậc 3.1 (IELTS 5.0 …)' trong khi bảng K71 xếp IELTS 5.0 ở Bậc 3.2."),
    ("cac_loai_chuong_trinh", "Các loại Chương trình Đào tạo tại HUST / 2. Chương trình Elitech",
     f"Đã thay bằng QĐ 12006 (học phí) và {K71}; số học phí và quy đổi trong ghi chú cũ là ước tính."),
    ("cac_loai_chuong_trinh", "Các loại Chương trình Đào tạo tại HUST / So sánh nhanh chuẩn ngoại ngữ", f"Đã thay bằng {K71}."),
    ("faq_ngoai_ngu", "FAQ Ngoại ngữ (Chuẩn đầu ra) / Chuẩn đầu ra theo chương trình", f"Đã thay bằng {K71}; quy đổi '~' trong ghi chú cũ không khớp bảng chính thức."),
    ("faq_ngoai_ngu", "FAQ Ngoại ngữ (Chuẩn đầu ra) / Các câu hỏi thường gặp / Tiến độ ngoại ngữ", f"Đã thay bằng bảng chuẩn theo tín chỉ tích lũy trong {K71}."),
    ("quy_dinh_ngoai_ngu", "Quy định Ngoại ngữ (Chuẩn đầu ra) / Chuẩn đầu ra theo chương trình", f"Đã thay bằng {K71}; quy đổi '~' trong ghi chú cũ không khớp bảng chính thức."),
    ("quy_dinh_ngoai_ngu", "Quy định Ngoại ngữ (Chuẩn đầu ra) / Tiến độ ngoại ngữ", f"Đã thay bằng bảng chuẩn theo tín chỉ tích lũy trong {K71}."),
    ("quy_dinh_ngoai_ngu", "Quy định Ngoại ngữ (Chuẩn đầu ra) / So sánh theo khóa",
     f"Đã thay bằng {K71} và QĐ 119/2021 (K65); số 'QĐ 2048/QĐ-ĐHBK (2024)' trong ghi chú cũ không đối chiếu được (bản PDF K68 để trống số)."),
    ("quy_dinh_canh_bao_va_tot_nghiep", "Cảnh báo học tập & Xét tốt nghiệp / Điều kiện nhận Đồ án / Khóa luận tốt nghiệp (ĐATN) / Điểm ĐATN",
     "Đã thay bằng QĐ 5445 (điểm quá trình = trung bình người hướng dẫn và phản biện; điểm cuối kỳ do hội đồng); ghi chú cũ "
     "nói 'trung bình cộng' ba điểm."),
    ("quy_dinh_canh_bao_va_tot_nghiep", "Cảnh báo học tập & Xét tốt nghiệp / Điều kiện nhận Đồ án / Khóa luận tốt nghiệp (ĐATN)$",
     f"Đã thay bằng QĐ 5445 (điều kiện nhận ĐATN), hd-datn-soict-2025 và {K71}."),
    ("thuc_tap_va_datn", "Thực tập Doanh nghiệp & Đồ án / Khóa luận tốt nghiệp / 2. Đồ án / Khóa luận tốt nghiệp (ĐATN) / Điều kiện nhận đồ án",
     f"Đã thay bằng QĐ 5445 (điều kiện nhận ĐATN), hd-datn-soict-2025 và {K71}."),
    ("quy_dinh_hoc_bong", "Quy định Học bổng / 1. Học bổng Khuyến khích học tập (KKHT) / Nguyên tắc xét",
     "Đã thay bằng Quy định KKHT 2023 (hd-hoc-bong-kkht-2023; quỹ 8% học phí khớp)."),
    ("quy_dinh_hoc_bong", "Quy định Học bổng / 1. Học bổng Khuyến khích học tập (KKHT) / Các mức học bổng",
     "Đã thay bằng Quy định KKHT 2023: loại A = 1,5 lần, loại B = 1,2 lần mức học bổng loại khá; ghi chú cũ ghi '150% / 120% học phí'."),
    ("quy_dinh_hoc_bong", "Quy định Học bổng / 1. Học bổng Khuyến khích học tập (KKHT)",
     "Đã thay bằng Quy định KKHT 2023 (hd-hoc-bong-kkht-2023); ghi chú cũ dẫn 'QĐ năm 2022' đã hết hiệu lực."),
    ("quy_dinh_hoc_bong", "Quy định Học bổng / 2. Học bổng Trần Đại Nghĩa", "Đã thay bằng Quy định học bổng Trần Đại Nghĩa 2026 (hd-hoc-bong-tdn-2026)."),
    ("quy_dinh_hoc_phi", "Quy định Học phí & Hỗ trợ tài chính / Mức học phí theo chương trình",
     "Đã thay bằng mức học phí chính thức năm học 2026–2027 (qd12006-2026); bảng cũ là số ước tính."),
    ("quy_dinh_hoc_phi", "Quy định Học phí & Hỗ trợ tài chính / Quy đổi Tín chỉ học tập",
     "Đã thay bằng Phụ lục II QĐ 12006 (qd12006-2026); các hệ số quy đổi trùng khớp."),
    ("quy_dinh_hoc_phi", "Quy định Học phí & Hỗ trợ tài chính / Hạn đóng học phí",
     "Đã thay bằng thông báo học phí học kỳ 2026.1 (tb-hocphi-20261) và hướng dẫn BHYT/học phí trong sổ tay CTSV."),
    ("quy_dinh_hoc_phi", "Quy định Học phí & Hỗ trợ tài chính / Học bổng khuyến khích học tập (KKHT)",
     "Đã thay bằng Quy định KKHT 2023: loại A = 1,5 lần, loại B = 1,2 lần mức loại khá; ghi chú cũ ghi '150% / 120% học phí'."),
    ("danh_sach_lien_he_can_bo", "Danh sách liên hệ Cán bộ & Hướng dẫn tìm Giảng viên / 1. Ban Đào tạo",
     "Đã thay bằng bảng thủ tục Ban Đào tạo 17/10/2026 (hd-thu-tuc-ban-dao-tao-2026, phòng 109 C1) và liên hệ đơn vị 2026 "
     "(hd-lien-he-don-vi-2026); ghi chú cũ ghi phòng 'C1-202A'."),
    ("danh_sach_lien_he_can_bo", "Danh sách liên hệ Cán bộ & Hướng dẫn tìm Giảng viên / 2. Ban Công tác Sinh viên",
     "Đã thay bằng liên hệ đơn vị 2026 (hd-lien-he-don-vi-2026), BHYT 2026 (hd-bhyt-2026), tư vấn tâm lý (hd-tu-van-tam-ly-2026)."),
    ("danh_sach_lien_he_can_bo", "Danh sách liên hệ Cán bộ & Hướng dẫn tìm Giảng viên / 4. Các đơn vị khác",
     "Đã thay bằng liên hệ đơn vị 2026, khám bệnh tại Trung tâm Y tế (hd-kham-benh-tram-y-te-2026) và hướng dẫn thư viện (hd-thuvien-2026)."),
    # Ban Đào tạo room: official texts differ (29/7/2026 contacts page: 106–108 C1; 29/7/2026 graduation
    # payment guide: 202 C1; 17/10/2026 procedures table: 109 C1 on every row). Only contact-only
    # archive notes are dropped; the bảo lưu/thôi học procedure notes stay (they are the only
    # step-by-step text and still say "C1-202A").
    ("lien_he_cac_phong_ban", "Bảng liên hệ nhanh các phòng ban / Ban Đào tạo (Nhà C1)$",
     f"{BDT}; ghi chú cũ ghi phòng 'C1-202A'."),
    ("faq_phuc_khao_diem", "FAQ Phúc khảo / Phúc tra điểm / Liên hệ hỗ trợ điểm chưa lên hệ thống$",
     f"{BDT} (dòng 08, Lê Quang Ninh, phòng 109 nhà C1); ghi chú cũ ghi phòng 'C1-202A'."),
    ("quy_dinh_hoc_phi", "Quy định Học phí & Hỗ trợ tài chính / Liên hệ hỗ trợ học phí$",
     f"{BDT}; ghi chú cũ ghi 'C1-202A bàn 2'. Phòng CTSV 'C1-104' vẫn có trong các ghi chú tham khảo khác."),
    ("so_tay_tan_sinh_vien", "Sổ tay Tân sinh viên – Các thủ tục cần biết / 5. Liên hệ hỗ trợ nhanh$",
     f"{BDT}; ghi chú cũ ghi Ban Đào tạo 'C1-202A'. Trung tâm Y tế có trong hd-kham-benh-tram-y-te-2026; "
     "phòng CTSV và thư viện vẫn có trong các ghi chú tham khảo khác."),
]


# Archive sections kept for their content but carrying a stated conflict: (stem, exact heading) -> note,
# appended as a "Ghi chú biên tập:" paragraph (the builder keeps it with every split part).
BDT_ROOM_NOTE = ("ghi chú cũ ghi Ban Đào tạo ở \"C1-202A bàn 6\"; bảng thủ tục Ban Đào tạo cập nhật 17/10/2026 "
                 "(hd-thu-tuc-ban-dao-tao-2026) ghi nộp trực tiếp tại phòng 109 nhà C1 (tầng 1 nhà C1); văn bản ngày "
                 "29/7/2026 ghi phòng 106–108 và 202 nhà C1. Khi nêu nơi nộp, dùng phòng 109 nhà C1 theo bài mới nhất.")
REVIEWED_NOTES = {
    ("faq_bao_luu_thoi_hoc", "FAQ Bảo lưu & Thôi học / 1. Bảo lưu (Nghỉ học tạm thời) / Thủ tục"): BDT_ROOM_NOTE,
    ("faq_bao_luu_thoi_hoc", "FAQ Bảo lưu & Thôi học / 2. Thôi học / Thủ tục"): BDT_ROOM_NOTE,
}


def archive_note(stem, heading):
    note = REVIEWED_NOTES.get((stem, heading))
    return f"\n\nGhi chú biên tập: {note}" if note else ""


def superseded_match(stem, heading, entry):
    s, prefix, _ = entry  # a trailing "$" means an exact heading match
    key, target = fold(heading), fold(prefix.rstrip("$"))
    return stem == s and (key == target if prefix.endswith("$") else key.startswith(target))


def unused_reviews(archive_sections):
    """REVIEWED_SUPERSEDED / REVIEWED_NOTES entries that match no (stem, heading) of the archive: a typo
    there would silently keep a reviewed-out section in the index, so the build fails on it."""
    pairs = list(archive_sections)
    unused = [f"REVIEWED_SUPERSEDED {entry[0]}: {entry[1]}" for entry in REVIEWED_SUPERSEDED
              if not any(superseded_match(stem, heading, entry) for stem, heading in pairs)]
    unused += [f"REVIEWED_NOTES {stem}: {heading}" for stem, heading in REVIEWED_NOTES if (stem, heading) not in pairs]
    return unused


def exclusion(stem, heading, body):
    key = fold(heading)
    leaf = key.split(" / ")[-1]
    for entry in REVIEWED_SUPERSEDED:
        if superseded_match(stem, heading, entry):
            return "superseded", entry[2]
    if stem == "quy_che_dao_tao_2025_tom_tat":
        return "superseded", "Đã thay bằng toàn văn QĐ 5445/QĐ-ĐHBK tách theo Điều."
    if stem == "quy_dinh_ky_luat" and leaf in {"cac muc xu ly ky luat (tang dan)",
                                               "quy trinh giai trinh va khieu nai",
                                               "don vi tiep nhan va thoi han xu ly"}:
        return "superseded", ("Đã thay bằng Quy chế công tác sinh viên 2026 (qd10370-2026, Điều 30–34) và "
                              "khung xử lý kỷ luật 2026 (hd-khung-ky-luat-2026). Ghi chú cũ mâu thuẫn: xếp "
                              "'cảnh báo học tập quá số lần' vào buộc thôi học do kỷ luật, hạn giải trình "
                              "05–07 ngày và hạn khiếu nại 15–30 ngày không có trong quy chế mới.")
    if stem == "minh_chung_ren_luyen_va_xu_ly_khieu_nai" and leaf.startswith("6. mot so nhom hoat dong"):
        return "superseded", ("Đã thay bằng Phụ lục 1 khung điểm rèn luyện 2026 (hd-ren-luyen-2026) "
                              "nêu đầy đủ tiêu chí, minh chứng và điểm.")
    if stem == "quy_dinh_hoc_phi" and "theo nd 81/2021" in key:
        return "superseded", ("Đã thay bằng Quy định miễn, giảm học phí, hỗ trợ chi phí học tập 2025 "
                              "(hd-mien-giam-hoc-phi-2025) theo NĐ 238/2025/NĐ-CP. Ghi chú cũ dựa trên NĐ 81/2021 "
                              "và gộp đối tượng ('khuyết tật hoàn cảnh khó khăn') khác văn bản mới.")
    if stem == "tai_lieu_bo_sung":
        return "engineering", "Ghi chú phát triển hệ thống, không phải tri thức tư vấn."
    if any(word in leaf for word in ["nguon", "lien ket lien quan"]):
        return "sources", "Đưa liên kết vào danh mục nguồn, không tạo thực thể từ URL."
    if any(word in leaf for word in ["chatbot", "mau cau hoi", "cau tra loi mau", "cach tra loi", "cach xu ly cau hoi", "khuyen nghi su dung", "goi y entity"]):
        return "editorial", "Hướng dẫn tác giả/chatbot hoặc câu hỏi minh họa."
    if stem == "thu_vien_ta_quang_buu" and "102" in key:
        return "review", "Phòng 102 chưa đối chiếu; bản cập nhật chỉ xác minh Phòng 111."
    if stem in {"thu_vien_ta_quang_buu", "thu_vien_ta_quang_buu_cap_nhat", "cap_nhat_chuan_ngoai_ngu_2026"}:
        return "superseded", "Thay bằng bản biên tập đã đối chiếu nguồn chính thức ngày 22/10/2026."
    if stem == "quy_dinh_hoc_phi" and any(word in key for word in ["muc hoc phi", "quy doi", "hoan hoc phi", "han dong"]):
        return "review", "Mức ước tính/công thức/chế tài cần văn bản gốc; thông báo đợt mới được tách riêng."
    if stem in {"quy_dinh_ngoai_ngu", "faq_ngoai_ngu", "cac_loai_chuong_trinh"} and any(
        word in key for word in ["chuan dau ra theo", "tien do ngoai ngu", "so sanh theo khoa", "so sanh nhanh chuan"]
    ):
        return "review", "Bảng quy đổi rút gọn hoặc phạm vi khóa cần đối chiếu phụ lục; không suy từ điểm TOEIC xấp xỉ."
    if stem == "quy_dinh_hoc_bong" and any(word in key for word in ["khuyen khich", "tran dai nghia", "179/2026", "cac muc hoc bong"]):
        return "review", "Điều kiện, mức tiền hoặc căn cứ pháp lý chưa xác minh đủ; có ngưỡng khác nhau giữa ghi chú và từng đợt."
    if "179/2026" in body:
        return "review", "Căn cứ học bổng cần đối chiếu văn bản chính thức trước khi đưa vào chỉ mục."
    if re.search(r"(?:IELTS|TOEIC)[^\n]*~\s*\d", body, re.I):
        return "review", "Quy đổi chứng chỉ xấp xỉ lặp ở bản tổng hợp; cần dùng đúng phụ lục quy đổi."
    if "GPA" in body and re.search(r"(?:150|120|100)\s*%\s*học phí", body, re.I):
        return "review", "Bảng mức học bổng lặp ở tài liệu khác, cần cùng mức kiểm chứng với bản gốc."
    if "dieu kien nhan do an" in key or "dieu kien nhan do an /" in key:
        return "review", "Điều kiện ĐATN chung chưa nêu đủ chương trình; không thay danh sách SoICT từ kỳ 2025.2."
    if stem == "danh_sach_lien_he_can_bo":
        return "review", "Danh bạ cá nhân/phòng làm việc có thể thay đổi, chưa đối chiếu lại toàn bộ."
    return None


def route(default, heading):
    if default in {"30_hoc_phan_soict", "31_hoc_phan_fami", "08_tai_nang_k71"}:
        return default
    key = fold(heading)
    rules = [("20_bhyt", ["bao hiem y te", "bhyt"]),
             ("22_di_chuyen", ["gui xe", "xe buyt"]),
             ("13_ren_luyen", ["ren luyen"]),
             ("11_hoc_phi", ["hoc phi", "cong no"]),
             ("09_ngoai_ngu", ["ngoai ngu", "hau kiem"]),
             ("05_bao_luu_thoi_hoc", ["bao luu", "tiep nhan tro lai", "thoi hoc"]),
             ("16_ho_so_giay_to", ["giay xac nhan", "ho so ca nhan", "mat the"]),
             ("18_he_thong_so", ["office 365", "tai khoan", "khoi phuc"]),
             ("06_datn_tot_nghiep", ["do an", "tot nghiep"]),
             ("21_tu_van_tam_ly", ["tam ly"])]
    return next((topic for topic, words in rules if any(word in key for word in words)), default)


def prepare_archive():
    archive_manifest = ARCHIVE / "sha256.json"
    if not archive_manifest.exists():
        files = sorted((ROOT / "input").glob("*.md"))
        if not files or any(p.name.startswith("kb_") for p in files):
            raise ValueError("Expected the original input before making its archive.")
        ARCHIVE.mkdir(parents=True, exist_ok=True)
        hashes = {}
        for path in files:
            target = ARCHIVE / path.name
            if target.exists() and digest(target) != digest(path):
                raise ValueError(f"Existing archive differs: {path.name}")
            shutil.copy2(path, target)
            hashes[path.name] = digest(path)
        archive_manifest.write_text(json.dumps(hashes, indent=2), encoding="utf-8")
    hashes = json.loads(archive_manifest.read_text(encoding="utf-8"))
    assert all(digest(ARCHIVE / name) == sha for name, sha in hashes.items())
    return hashes


def build(budget=640, publish=False):
    """Build with stable IDs and source-isolated input files."""
    import sys
    if str(ROOT) not in sys.path:
        sys.path.insert(0, str(ROOT))
    from scripts.corpus_builder_v4 import build as implementation
    return implementation(budget, publish)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--budget", type=int, default=640)
    parser.add_argument("--publish", action="store_true")
    args = parser.parse_args()
    build(args.budget, args.publish)

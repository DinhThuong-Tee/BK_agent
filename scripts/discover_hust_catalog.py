"""List HUST document directory entries without opening individual documents."""

import re
from pathlib import Path
from urllib.parse import urljoin

import requests
from bs4 import BeautifulSoup


ROOT = Path(__file__).resolve().parents[1]
REPORT = ROOT / "reports/corpus_coverage_hust.md"
BASE = "https://ctt.hust.edu.vn"
CTSV = "https://ctsv.hust.edu.vn/so-tay-sv/68/cac-quy-dinh-va-bieu-mau-thuong-dung"

CTSV_TITLES = [
    "Quy chế đào tạo 2025 (và bản giới thiệu điểm mới)",
    "Quy chế đào tạo 2023 (cũ)",
    "Quy định ngoại ngữ áp dụng từ K71",
    "Quy định ngoại ngữ áp dụng từ K70",
    "Quy định ngoại ngữ áp dụng từ K68",
    "Quy định ngoại ngữ áp dụng từ K65",
    "Quy định ngoại ngữ K63–K64 chương trình chuẩn",
    "Quy định ngoại ngữ chương trình Elitech K62–K64",
    "Hướng dẫn học chuyển tiếp kỹ sư chuyên sâu đặc thù 180 TC",
    "Quy định tổ chức dạy học trực tuyến",
    "Quy định tổ chức thi trực tuyến",
    "Quy định công nhận tín chỉ và chuyển đổi kết quả học phần tương đương",
    "Quy chế công tác sinh viên hệ đại học chính quy",
    "Quy định học bổng khuyến khích học tập",
    "Quy định học bổng Trần Đại Nghĩa",
    "Quy định miễn giảm học phí, hỗ trợ chi phí học tập và hỗ trợ học tập",
    "Quy định quản lý, hỗ trợ sinh viên nước ngoài",
    "Quy định tổ chức đội tuyển Olympic môn học",
    "Quy định đánh giá điểm rèn luyện sinh viên và khung điểm",
    "Quy định hỗ trợ, quản lý câu lạc bộ sinh viên",
    "Quy định miễn học GDQP-AN (Điều 4)",
    "Quy định hỗ trợ sinh viên khuyết tật",
]


def main():
    items = []
    for page in range(1, 10):
        listing = f"{BASE}/DisplayWeb/DisplayQuyChe?tag=%C4%90T%C4%90H&page={page}"
        response = requests.get(listing, timeout=30)
        response.raise_for_status()
        soup = BeautifulSoup(response.text, "html.parser")
        for a in soup.find_all("a"):
            if "DisplayBaiViet?baiviet=" not in str(a.get("href")):
                continue
            title = a.get_text(" ", strip=True)
            if not title:
                continue
            items.append((title, urljoin(BASE, a["href"])))
    assert len(items) == 83, f"Listing changed: {len(items)} entries"
    lines = [
        "\n## Danh mục văn bản tìm thấy\n",
        "Đã liệt kê trước khi mở văn bản, ngày 13/11/2026. Nguồn danh mục: "
        f"[9 trang Quy định–Quy chế ĐTĐH]({BASE}/DisplayWeb/DisplayQuyChe?tag=%C4%90T%C4%90H) "
        f"và [Sổ tay CTSV]({CTSV}). Cột QĐ/năm để `chưa nêu` khi trang danh mục không nêu; "
        "sẽ bổ sung sau khi đọc văn bản. Danh mục ĐTĐH có một số mục SĐH/thông báo do chính trang HUST gắn chung tag; "
        "giữ nguyên để kiểm kê đầy đủ, không mặc nhiên đưa vào corpus.\n",
        "| STT | Văn bản/mục được liệt kê | Số QĐ | Năm trên tên | URL danh mục |",
        "|---:|---|---|---|---|",
    ]
    for i, (title, url) in enumerate(items, 1):
        title = title.replace("|", "\\|")
        years = re.findall(r"20\d{2}", title)
        year = ", ".join(dict.fromkeys(years)) if years else "chưa nêu"
        decision = "5445/QĐ-ĐHBK" if "Quy chế đào tạo năm 2025" in title else "chưa nêu"
        lines.append(f"| {i} | {title} | {decision} | {year} | [Trang]({url}) |")
    lines += [
        "\n### Sổ tay CTSV: các văn bản được liệt kê\n",
        "Trang sổ tay liệt kê 22 tên dưới đây; liên kết chi tiết của trang được tải động nên "
        "URL đang trỏ về trang danh mục. Những mục trùng danh mục ĐTĐH vẫn được giữ để kiểm kê.\n",
        "| STT | Văn bản | Số QĐ | Năm | URL danh mục |",
        "|---:|---|---|---|---|",
    ]
    for i, title in enumerate(CTSV_TITLES, 1):
        year = "2025" if "2025" in title else "2023" if "2023" in title else "chưa nêu"
        lines.append(f"| {i} | {title} | chưa nêu | {year} | [Sổ tay]({CTSV}) |")
    REPORT.write_text(REPORT.read_text(encoding="utf-8") + "\n".join(lines) + "\n", encoding="utf-8")
    print(f"Cataloged {len(items)} training directory entries and {len(CTSV_TITLES)} CTSV entries")


if __name__ == "__main__":
    main()

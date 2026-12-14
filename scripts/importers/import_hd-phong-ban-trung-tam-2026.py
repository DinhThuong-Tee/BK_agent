"""Import the hust.edu.vn page "Văn phòng – Ban – Trung tâm" (fetch_hust_pages.py): room, phone, email and website
of every central office and centre, dated 2026-11-04 on the page.

The page is a one-column table, one cell per unit ("Ban Đào tạo (link) Văn phòng: C1 - 109, 110 Điện thoại: …
Email: …"). Each cell is split at its labels into a real table; values are kept verbatim (including the page's
"pt da@hust.edu.vn"). Two sections: Văn phòng and Ban; Trung tâm and other units.

    .venv\\Scripts\\python.exe -X utf8 scripts/importers/import_hd-phong-ban-trung-tam-2026.py
"""

from pathlib import Path
import re
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctt_page import front, load
from scripts.importers._vn_pdf import md_table, write_update

SID = "hd-phong-ban-trung-tam-2026"
LABEL = "Danh bạ Văn phòng – Ban – Trung tâm (hust.edu.vn)"
FIELDS = ["Văn phòng", "Văn thư, đóng dấu", "Văn phòng Ban Giám đốc", "Điện thoại", "Liên hệ tuyển sinh", "Email",
          "Website", "Fanpage", "Facebook Page"]
LABELS = re.compile(r"\s*\b(" + "|".join(re.escape(f) for f in FIELDS) + r"):\s*")


def rows(lines):
    out = []
    for line in lines:
        if not line.startswith("| ") or set(line) <= {"|", "-"}:
            continue
        cell = line.strip("| ").strip()
        head, *rest = LABELS.split(cell)
        unit = re.sub(r"\s*\((?:https?:)?[^)]*\)\s*$", "", head).strip()
        link = re.search(r"\(((?:https?://)[^)]*)\)\s*$", head)
        pairs = list(zip(rest[0::2], (v.strip() for v in rest[1::2])))
        assert {k for k, _ in pairs} <= set(FIELDS), pairs
        values = {k: v for k, v in pairs if k not in ("Điện thoại", "Liên hệ tuyển sinh")}
        office = "; ".join(f"{k}: {values[k]}" if k != "Văn phòng" else values[k]
                           for k in ("Văn phòng", "Văn thư, đóng dấu", "Văn phòng Ban Giám đốc") if k in values)
        # A phone belongs to the sub-office named just before it (Văn phòng Đại học lists two).
        phones, where = [], None
        for k, v in pairs:
            if k in ("Văn thư, đóng dấu", "Văn phòng Ban Giám đốc"):
                where = k
            elif k == "Điện thoại":
                phones.append(v + (f" ({where})" if where else ""))
            elif k == "Liên hệ tuyển sinh":
                phones.append(v + " (tuyển sinh)")
        phone = "; ".join(phones)
        web = "; ".join(values[k] for k in ("Website", "Fanpage", "Facebook Page") if k in values)
        out.append([unit, office or "—", phone or "—", values.get("Email", "—"), web or (link[1] if link else "—")])
    return out


def main():
    meta, lines = load(SID)
    table = rows(lines)
    assert len(table) == 20, len(table)
    assert next(r for r in table if r[0] == "Ban Đào tạo")[1] == "C1 - 109, 110"
    header = ["Đơn vị", "Văn phòng", "Điện thoại", "Email", "Website / trang liên kết"]
    legend = ("Chú giải: \"—\" là trang không ghi. Cột \"Website / trang liên kết\" lấy website, fanpage nếu trang ghi; "
              "nếu không, lấy link gắn ở tên đơn vị.")
    offices = [r for r in table if not r[0].startswith(("Trung tâm", "Nhà xuất bản"))]
    centres = [r for r in table if r[0].startswith(("Trung tâm", "Nhà xuất bản"))]
    sections = [
        f"## Phòng, điện thoại, email Văn phòng Đại học và các Ban (Ban Đào tạo, Ban Công tác sinh viên, Ban Tài chính - "
        f"Kế hoạch, Ban Hợp tác đối ngoại, Ban Cơ sở vật chất…) — {LABEL}\n\n"
        + md_table(header, offices) + "\n\n" + legend,
        f"## Phòng, điện thoại, email các Trung tâm (Dịch vụ và Hỗ trợ Bách khoa – ký túc xá, Y tế, Chuyển đổi số, "
        f"Truyền thông và Tri thức số – thư viện, Sáng tạo và Khởi nghiệp, Khảo thí ngoại ngữ…) — {LABEL}\n\n"
        + md_table(header, centres) + "\n\n" + legend
        + "\n\nGhi chú biên tập: Quy chế công tác sinh viên (QĐ 10370, Điều 47) giao Trung tâm Dịch vụ và Hỗ trợ "
          "Bách khoa phối hợp sắp xếp chỗ ở nội trú (ký túc xá); trang câu hỏi thường gặp của Thư viện Tạ Quang Bửu "
          "giới thiệu thời gian phục vụ và liên hệ của Trung tâm Truyền thông và Tri thức số.",
    ]
    flat = " ".join(lines)
    for row in table:
        for value in row[1:]:
            for number in re.findall(r"\d+", value):
                assert number in flat, (row[0], number)
    data = front(SID, meta, meta["title"], None, None,
                 f"Trang hust.edu.vn, đăng {meta['published_on']}, sửa {meta['modified_on']}; bảng tách theo nhãn, "
                 "giá trị chép nguyên văn.")
    data["scope"] = data["scope"].split(" Trang không ghi ngày đăng")[0]
    data.update(issued_on=meta["published_on"], validity="hien_hanh")
    write_update(SID, "17_don_vi_lien_he", data, sections)
    print(SID, len(offices), "offices", len(centres), "centres")


if __name__ == "__main__":
    main()

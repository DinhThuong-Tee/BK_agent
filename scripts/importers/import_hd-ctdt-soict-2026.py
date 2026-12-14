"""Import the current SoICT curriculum books (fetch_soict_ctdt.py) with _ctdt_pdf: for IT1, IT-E7 and IT-E15 the
programme structure, the full course list with planned semesters and the latest change-log pages (`use_pages` in
meta.json). IT-EP is not imported (see fetch_soict_ctdt.py). The course outlines of the same books are already in hd-ctdt-hoc-phan-soict-2026.
"""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import main

if __name__ == "__main__":
    main("hd-ctdt-soict-2026", "Chương trình đào tạo Trường Công nghệ Thông tin và Truyền thông (soict.hust.edu.vn)",
         "Cấu trúc, danh mục học phần và kế hoạch học tập chuẩn, và các lần cập nhật gần nhất của IT1 (K70, bản "
         "2025.03.28), IT-E7 (bản 4.4, 07/10/2026) và IT-E15 (bản 11/11/2025).")

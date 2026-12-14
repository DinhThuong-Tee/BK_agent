"""Import the current curriculum PDFs of Trường Hóa và Khoa học Sự sống (fetch_scls_ctdt.py) with _ctdt_pdf."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctdt_pdf import main

if __name__ == "__main__":
    main("hd-ctdt-scls-2026", "Khung chương trình đào tạo Trường Hóa và Khoa học Sự sống (scls.hust.edu.vn)",
         "Bản hiện hành (khóa 70, CH1 cả khóa 71) của 10 chương trình do Trường Hóa và Khoa học Sự sống quản lý "
         "(CH1, CH2, CH-E11, CH-E20, BF1, BF2, BF-E12, BF-E19, EV1, EV2), tải từ mục Chương trình đào tạo của "
         "scls.hust.edu.vn; trang trường không ghi khoa quản lý từng chương trình.")

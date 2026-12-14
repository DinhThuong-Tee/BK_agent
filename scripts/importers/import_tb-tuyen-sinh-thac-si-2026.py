"""Import hust.edu.vn page "Thông báo tuyển sinh trình độ Thạc sĩ năm 2026"; spec in _hust_page.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._hust_page import main

if __name__ == "__main__":
    main("tb-tuyen-sinh-thac-si-2026")

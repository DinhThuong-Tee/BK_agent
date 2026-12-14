"""Import hust.edu.vn page "Câu lạc bộ sinh viên"; spec in _hust_page.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._hust_page import main

if __name__ == "__main__":
    main("hd-cau-lac-bo-sinh-vien-2026")

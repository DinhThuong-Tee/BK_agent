"""Import hd-thu-vien-chinh-sach-tai-nguyen-so-2026; spec in _library_page.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._library_page import main

if __name__ == "__main__":
    main("hd-thu-vien-chinh-sach-tai-nguyen-so-2026")

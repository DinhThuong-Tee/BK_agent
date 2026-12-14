"""Import CTSV handbook article DocumentID 73 ("Hướng dẫn làm thủ tục thanh toán ra Trường"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-thanh-toan-ra-truong-2026")

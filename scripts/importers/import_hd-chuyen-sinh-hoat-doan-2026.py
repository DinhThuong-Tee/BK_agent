"""Import CTSV handbook article DocumentID 133 ("Hướng dẫn làm thủ tục chuyển sinh hoạt đoàn cho tân sinh viên"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-chuyen-sinh-hoat-doan-2026")

"""Import CTSV handbook article DocumentID 98 ("PHÒNG TƯ VẤN HỌC TẬP & TÂM LÝ SINH VIÊN"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-tu-van-tam-ly-2026")

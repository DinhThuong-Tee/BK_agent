"""Import CTSV handbook article DocumentID 115 ("Chi bộ sinh viên và quy trình chuyển sinh hoạt Đảng."); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-chuyen-sinh-hoat-dang-2026")

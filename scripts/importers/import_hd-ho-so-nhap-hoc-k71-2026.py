"""Import CTSV handbook article DocumentID 40 ("Hướng dẫn chuẩn bị hồ sơ nhập học cho sinh viên Khóa 71"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-ho-so-nhap-hoc-k71-2026")

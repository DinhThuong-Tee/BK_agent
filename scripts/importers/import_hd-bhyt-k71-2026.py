"""Import CTSV handbook article DocumentID 51 ("Thông tin về mua bảo hiểm y tế (bắt buộc) cho sinh viên khóa 71"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-bhyt-k71-2026")

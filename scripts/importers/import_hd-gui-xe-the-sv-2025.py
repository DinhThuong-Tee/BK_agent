"""Import CTSV handbook article DocumentID 131 ("Sử dụng thẻ sinh viên để gửi xe đạp, xe máy"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-gui-xe-the-sv-2025")

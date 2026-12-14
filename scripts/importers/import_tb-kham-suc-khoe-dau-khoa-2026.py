"""Import CTSV handbook article DocumentID 146 ("Thông báo khám sức khỏe đầu khóa"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("tb-kham-suc-khoe-dau-khoa-2026")

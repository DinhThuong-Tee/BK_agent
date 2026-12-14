"""Import CTSV handbook article DocumentID 43 ("Lịch nộp hồ sơ nhập học 25 - 28/8/2026"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("tb-lich-nop-ho-so-nhap-hoc-2026")

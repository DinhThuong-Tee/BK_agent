"""Import CTSV handbook article DocumentID 83 ("Tuần định hướng tân sinh viên K71"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-tuan-dinh-huong-k71-2026")

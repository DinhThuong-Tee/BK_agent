"""Import CTSV handbook article DocumentID 136 ("[K71] Bảo hiểm thân thể tự nguyện dành cho Tân sinh viên"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-bao-hiem-than-the-k71-2026")

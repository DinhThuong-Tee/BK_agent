"""Import CTSV handbook article DocumentID 116 ("Quy định quản lý, hỗ trợ sinh viên nước ngoài học tập tại Đại học Bách khoa Hà Nội"); spec in _ctsv_handbook.SPECS."""

from pathlib import Path
import sys

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from scripts.importers._ctsv_handbook import main

if __name__ == "__main__":
    main("hd-sv-nuoc-ngoai-2026")
